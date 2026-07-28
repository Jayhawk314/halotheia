# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""Blind-injection benchmark orchestration for Rockwood.

The detector runs without the private manifest. Scoring occurs afterward.
Because this benchmark is developed in the same project as the detector, its
metrics are development evidence only and must never be reported as independent
field accuracy.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from time import perf_counter

from noesis.audit.fusion import fuse_structural_findings
from noesis.audit.injections import inject_rockwood, write_manifest
from noesis.audit.rockwood import ap_recovery, read_tables, referential_integrity
from noesis.audit.structural import (
    build_rockwood_accounting_graph,
    directed_round_trip_findings,
    document_chain_findings,
    relational_twin_findings,
)
from noesis.audit.triage import triage_disbursements


_STATUS = "DEVELOPMENT_BLIND_INJECTION_NOT_INDEPENDENT_ACCURACY"


def _signature(verdict) -> tuple:
    return (
        verdict.domain,
        tuple(verdict.key),
        verdict.verdict,
        verdict.reason,
    )


def _new_findings(injected: list, pristine: list) -> list:
    baseline = {_signature(verdict) for verdict in pristine}
    return [
        verdict for verdict in injected
        if _signature(verdict) not in baseline
    ]


def _existing(tables: dict) -> tuple[list, dict]:
    start = perf_counter()
    referential = referential_integrity(tables)
    recovery = ap_recovery(tables)
    return (
        referential["findings"] + recovery["findings"],
        {
            "runtime_seconds": perf_counter() - start,
            "referential_findings": len(referential["findings"]),
            "ap_findings": len(recovery["findings"]),
        },
    )


def _structural_components(tables: dict) -> tuple[dict[str, list], dict]:
    start = perf_counter()
    chains, chain_route = document_chain_findings(tables)
    twin_start = perf_counter()
    twins, twin_route, twin_refusals = relational_twin_findings(tables)
    twin_seconds = perf_counter() - twin_start
    graph = build_rockwood_accounting_graph(tables)
    cycles, cycle_stats = directed_round_trip_findings(graph)
    triage = triage_disbursements(tables)
    fusion = fuse_structural_findings({
        "findings": chains + twins + cycles, "triage": triage,
    })
    return (
        {
            "document_chains": chains,
            "relational_twins": twins,
            "cycles": cycles,
            "triage": list(triage.research),
            "fusion": list(fusion.fused),
        },
        {
            "runtime_seconds": perf_counter() - start,
            "component_runtime_seconds": {
                "relational_twins": twin_seconds,
            },
            "routing": {
                "document_chains": chain_route,
                "relational_twins": twin_route,
            },
            "cycle_stats": cycle_stats,
            "graph_stats": {
                "nodes": len(graph.nodes),
                "edges": len(graph.edges),
            },
            "refusals": twin_refusals,
        },
    )


def _flatten(components: dict[str, list]) -> list:
    return [
        finding
        for component in components.values()
        for finding in component
    ]


def _serialized(findings: list) -> str:
    return json.dumps(
        [finding.to_dict() for finding in findings],
        sort_keys=True,
        default=str,
    )


def score_findings(findings: list, manifest) -> dict:
    """Score conditions, not rows; legitimate controls count as negatives."""
    payload = _serialized(findings)
    detected = {
        entry.id: all(token in payload for token in entry.tokens)
        for entry in manifest
    }
    anomalies = [entry for entry in manifest if entry.expected == "anomaly"]
    controls = [entry for entry in manifest if entry.expected == "control"]
    true_positive = sum(detected[entry.id] for entry in anomalies)
    false_negative = len(anomalies) - true_positive
    false_positive = sum(detected[entry.id] for entry in controls)
    true_negative = len(controls) - false_positive
    precision = (
        true_positive / (true_positive + false_positive)
        if true_positive + false_positive else None
    )
    recall = true_positive / len(anomalies) if anomalies else None
    specificity = true_negative / len(controls) if controls else None
    return {
        "conditions": len(manifest),
        "positive_conditions": len(anomalies),
        "control_conditions": len(controls),
        "true_positive": true_positive,
        "false_negative": false_negative,
        "false_positive": false_positive,
        "true_negative": true_negative,
        "precision": precision,
        "recall": recall,
        "specificity": specificity,
        "detected": detected,
        "false_positive_patterns": [
            entry.pattern
            for entry in controls if detected[entry.id]
        ],
        "missed_patterns": [
            entry.pattern
            for entry in anomalies if not detected[entry.id]
        ],
    }


def _review_reduction(tables: dict, structural_meta: dict) -> dict:
    population = sum(
        len(list(getattr(tables.get(name), "records", ())))
        for name in ("Purchase_orders", "Vouchers", "Payments", "Value_flows")
        if tables.get(name) is not None
    )
    routes = structural_meta["routing"]
    escalated = (
        routes["document_chains"]["escalated"]
        + routes["relational_twins"]["escalated"]
        + structural_meta["cycle_stats"]["cycles"]
    )
    percent = 100 * escalated / population if population else 0.0
    return {
        "population_records": population,
        "records_or_pairs_escalated": escalated,
        "escalated_pct": round(percent, 4),
        "review_reduction_pct": round(100 - percent, 4),
        "note": (
            "Pair/cycle review units are combined with record counts; this is a "
            "triage workload proxy, not audited labor savings."
        ),
    }


def benchmark_rockwood(pristine_tables: dict) -> dict:
    """Run A/B/C and component ablations on a private injected copy."""
    injected = inject_rockwood(pristine_tables)

    pristine_existing, pristine_existing_meta = _existing(pristine_tables)
    pristine_components, pristine_structural_meta = _structural_components(
        pristine_tables
    )
    injected_existing, injected_existing_meta = _existing(injected.tables)
    injected_components, injected_structural_meta = _structural_components(
        injected.tables
    )

    existing_new = _new_findings(injected_existing, pristine_existing)
    structural_new_by_component = {
        name: _new_findings(
            injected_components[name], pristine_components[name]
        )
        for name in injected_components
    }
    structural_new = _flatten(structural_new_by_component)
    combined_new = existing_new + structural_new

    runs = {
        "A_existing_only": {
            "score": score_findings(existing_new, injected.manifest),
            "runtime_seconds": injected_existing_meta["runtime_seconds"],
            "new_findings": len(existing_new),
        },
        "B_structural_only": {
            "score": score_findings(structural_new, injected.manifest),
            "runtime_seconds": injected_structural_meta["runtime_seconds"],
            "new_findings": len(structural_new),
        },
        "C_combined": {
            "score": score_findings(combined_new, injected.manifest),
            "runtime_seconds": (
                injected_existing_meta["runtime_seconds"]
                + injected_structural_meta["runtime_seconds"]
            ),
            "new_findings": len(combined_new),
        },
    }
    ablations = {
        name: {
            "score": score_findings(findings, injected.manifest),
            "new_findings": len(findings),
        }
        for name, findings in structural_new_by_component.items()
    }

    ordinary_detected = runs["A_existing_only"]["score"]["detected"]
    structural_detected = runs["B_structural_only"]["score"]["detected"]
    structural_only_wins = [
        entry.id for entry in injected.manifest
        if entry.expected == "anomaly"
        and structural_detected[entry.id]
        and not ordinary_detected[entry.id]
    ]

    return {
        "validation_status": _STATUS,
        "accuracy_claim_allowed": False,
        "warning": (
            "The injections and detector are developed in the same project. "
            "Metrics support regression and ablation decisions only."
        ),
        "manifest": [entry.to_dict() for entry in injected.manifest],
        "runs": runs,
        "ablations": ablations,
        "structural_only_wins": structural_only_wins,
        "review_reduction": _review_reduction(
            injected.tables, injected_structural_meta
        ),
        "pristine": {
            "existing_findings": len(pristine_existing),
            "structural_findings": len(_flatten(pristine_components)),
            "existing_runtime_seconds": pristine_existing_meta["runtime_seconds"],
            "structural_runtime_seconds": (
                pristine_structural_meta["runtime_seconds"]
            ),
        },
        "injected": {
            "existing_meta": injected_existing_meta,
            "structural_meta": injected_structural_meta,
        },
    }


def write_result(result: dict, path: str | Path) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(result, indent=2, default=str),
        encoding="utf-8",
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Run the local Rockwood blind-injection development benchmark"
    )
    parser.add_argument(
        "--acl",
        default=(
            "data/external/audit/acl_sample/extracted/"
            "ACL_Rockwood/ACL_Rockwood.ACL"
        ),
    )
    parser.add_argument(
        "--result", default="state/rockwood_blind_benchmark.json"
    )
    parser.add_argument(
        "--manifest", default="state/rockwood_injection_manifest.json"
    )
    args = parser.parse_args(argv)

    pristine = read_tables(args.acl)
    injected = inject_rockwood(pristine)
    # The manifest is sealed separately and is not an input to detector calls.
    write_manifest(injected.manifest, args.manifest)
    result = benchmark_rockwood(pristine)
    write_result(result, args.result)
    summary = result["runs"]["C_combined"]["score"]
    print(json.dumps({
        "validation_status": result["validation_status"],
        "combined": summary,
        "structural_only_wins": result["structural_only_wins"],
        "review_reduction": result["review_reduction"],
        "result": args.result,
        "manifest": args.manifest,
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
