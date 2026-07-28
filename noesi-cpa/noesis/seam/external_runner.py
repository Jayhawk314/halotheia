# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""Isolated bridge into the existing GRID, SEC, CHEM, and SILICON repositories.

Run this file in a child interpreter.  Both sibling repositories expose
top-level packages named ``core`` and cannot safely share one interpreter.
The subprocess boundary is therefore deliberate isolation, not incidental
plumbing.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys


PROTOCOL = "noesis-seam-external-v1"


def _record(
    *,
    domain: str,
    key: list,
    verdict: str,
    policy: str,
    sources: list[str],
    score: float | None,
    reason: str,
    evidence: dict,
) -> dict:
    return {
        "domain": domain,
        "key": key,
        "verdict": verdict,
        "policy": policy,
        "sources": sources,
        "score": score,
        "reason": reason,
        "evidence": evidence,
    }


def _grid_report_records(
    report,
    *,
    level: str,
    entity_kind: str,
    tolerance: float,
) -> list[dict]:
    """Normalize a native GridCoherenceChecker report without rejudging it."""
    native_map = {
        "GLUE": "AGREE",
        "TENSION": "TENSION",
        "CONTRADICT": "CLASH",
    }
    records = []
    for pair in report.pairs:
        for item in pair.verdicts:
            records.append(
                _record(
                    domain="grid",
                    key=[level, entity_kind, item.plant_id, "net_generation_mwh"],
                    verdict=native_map[item.verdict],
                    policy="komposos-grid.relative-discrepancy.v1",
                    sources=[item.source_a, item.source_b],
                    score=float(item.discrepancy),
                    reason=(
                        f"{item.verdict}: relative discrepancy "
                        f"{item.discrepancy:.6g} at tolerance {tolerance:.6g}"
                    ),
                    evidence={
                        "level": level,
                        "entity_kind": entity_kind,
                        "value_a": float(item.value_a),
                        "value_b": float(item.value_b),
                        "unit": "MWh",
                        "tolerance": tolerance,
                        "native_verdict": item.verdict,
                    },
                )
            )
    return records


def _grid_coverage_records(
    sections,
    *,
    level: str,
    entity_kind: str,
) -> list[dict]:
    """Make the native overlap check's uncovered entities explicit."""
    if len(sections) != 2:
        raise ValueError("coverage receipts currently require exactly two sections")
    first, second = sections
    records = []
    for entity in sorted(first.coverage ^ second.coverage):
        observed = first if entity in first.coverage else second
        missing = second if observed is first else first
        records.append(
            _record(
                domain="grid",
                key=[level, entity_kind, entity, "net_generation_mwh"],
                verdict="ORPHAN",
                policy="komposos-grid.coverage.v1",
                sources=[observed.source],
                score=None,
                reason=f"{missing.source} has no value for this {entity_kind} key",
                evidence={
                    "level": level,
                    "entity_kind": entity_kind,
                    "observed_value": float(observed.values[entity]),
                    "missing_source": missing.source,
                    "unit": "MWh",
                },
            )
        )
    return records


def _grid_crosswalk_records(crosswalk) -> list[dict]:
    records = []
    for merge in crosswalk.merges:
        records.append(
            _record(
                domain="grid",
                key=["level1", "facility_crosswalk", merge.facility_id],
                verdict="AGREE",
                policy="komposos-grid.facility-crosswalk.v1",
                sources=[merge.high_source, merge.low_source],
                score=float(merge.post_discrepancy),
                reason=(
                    f"accepted facility quotient: discrepancy "
                    f"{merge.pre_discrepancy:.6g} -> {merge.post_discrepancy:.6g}"
                ),
                evidence={
                    "facility_id": merge.facility_id,
                    "members": list(merge.members),
                    "pre_discrepancy": float(merge.pre_discrepancy),
                    "post_discrepancy": float(merge.post_discrepancy),
                },
            )
        )
    return records


def _grid_sheaf_record(audit, sections, *, entity_kind: str) -> dict:
    offenders = [
        {
            "entity": item.entity,
            "source_high": item.source_high,
            "source_low": item.source_low,
            "ratio": float(item.ratio),
            "residual": float(item.residual),
        }
        for item in audit.offenders[:20]
    ]
    return _record(
        domain="grid",
        key=["global", entity_kind, "sheaf_audit"],
        verdict="AGREE" if audit.stable else "CLASH",
        policy="komposos-grid.sheaf-audit.v1",
        sources=[section.source for section in sections],
        score=float(audit.energy_leak),
        reason=(
            "a global source calibration exists"
            if audit.stable
            else "sections have a global sheaf obstruction"
        ),
        evidence={
            "energy_leak": float(audit.energy_leak),
            "stable": bool(audit.stable),
            "n_edges": int(audit.n_edges),
            "n_skipped": int(audit.n_skipped),
            "gauge": {key: float(value) for key, value in audit.gauge.items()},
            "calibration": {
                key: float(value) for key, value in audit.calibration.items()
            },
            "reference_source": audit.reference_source,
            "offender_count": len(audit.offenders),
            "top_offenders": offenders,
        },
    )


def run_grid(request: dict | None = None) -> dict:
    """Run the native GRID pipeline in fixture, pipeline-fixture, or file mode."""
    from domains.grid.coherence import (  # type: ignore[import-not-found]
        GridCoherenceChecker,
        sections_from_records,
    )

    request = dict(request or {})
    mode = request.get("mode", "fixture")
    year = int(request.get("year", 2023))
    tolerance = float(request.get("tolerance", 0.02))
    planted = []
    input_files = {}

    if mode in {"fixture", "pipeline_fixture"}:
        from domains.grid.sources.synthetic import (  # type: ignore[import-not-found]
            make_synthetic_pair,
        )

        source_a, source_b, planted = make_synthetic_pair(
            n_plants=80,
            noise=0.005,
            n_contradictions=8,
            overlap=0.8,
            seed=17,
        )
        sources = [source_a, source_b]
    elif mode == "files":
        from domains.grid.sources.egrid import EGridSource  # type: ignore[import-not-found]
        from domains.grid.sources.eia923 import EIA923Source  # type: ignore[import-not-found]

        egrid_path = Path(request["egrid_path"])
        eia923_path = Path(request["eia923_path"])
        for label, path in (("eGRID", egrid_path), ("EIA-923", eia923_path)):
            if not path.is_file():
                raise FileNotFoundError(f"{label} workbook does not exist: {path}")
        sources = [
            EGridSource(egrid_path, year=year),
            EIA923Source(eia923_path, year=year),
        ]
        input_files = {
            "egrid_path": str(egrid_path.resolve()),
            "eia923_path": str(eia923_path.resolve()),
        }
    else:
        raise ValueError(f"unsupported GRID mode: {mode!r}")

    # Each loader is called once; all downstream stages consume the same records.
    loaded = {source.name: source.load() for source in sources}
    sections = sections_from_records(loaded)
    checker = GridCoherenceChecker(tolerance=tolerance)
    level0 = checker.check(sections)
    output = _grid_report_records(
        level0,
        level="level0",
        entity_kind="plant",
        tolerance=tolerance,
    )
    output.extend(
        _grid_coverage_records(sections, level="level0", entity_kind="plant")
    )
    stages = ["level0"]
    final_sections = sections
    crosswalk_count = 0

    if mode != "fixture" and bool(request.get("discover_crosswalk", True)):
        from domains.grid.crosswalk import discover_crosswalk  # type: ignore[import-not-found]

        crosswalk = discover_crosswalk(
            level0,
            {section.source: section for section in sections},
            loaded,
            tolerance=tolerance,
        )
        crosswalk_count = len(crosswalk.merges)
        output.extend(_grid_crosswalk_records(crosswalk))
        if crosswalk.merges:
            final_sections = crosswalk.apply_all(sections)
            level1 = checker.check(final_sections)
            output.extend(
                _grid_report_records(
                    level1,
                    level="level1",
                    entity_kind="facility",
                    tolerance=tolerance,
                )
            )
            output.extend(
                _grid_coverage_records(
                    final_sections,
                    level="level1",
                    entity_kind="facility",
                )
            )
            stages.append("level1")

    if mode != "fixture" and bool(request.get("sheaf", True)):
        from domains.grid.sheaf_audit import sheaf_audit  # type: ignore[import-not-found]

        output.append(
            _grid_sheaf_record(
                sheaf_audit(final_sections),
                final_sections,
                entity_kind="facility" if crosswalk_count else "plant",
            )
        )
        stages.append("sheaf")

    truth = [
        ["level0", "plant", plant_id, "net_generation_mwh"]
        for plant_id in planted
    ]
    return {
        "protocol": PROTOCOL,
        "domain": "grid",
        "repo_checker": "domains.grid.coherence.GridCoherenceChecker",
        "records": output,
        "truth_clashes": truth,
        "mode": mode,
        "year": year,
        "tolerance": tolerance,
        "stages": stages,
        "crosswalk_merges": crosswalk_count,
        "input_files": input_files,
    }


def _two_cell_payload(cell) -> dict:
    return {
        "source_morphism": cell.source_morphism,
        "target_morphism": cell.target_morphism,
        "label": cell.label,
        "confidence": float(cell.confidence),
        "privilege_level": int(cell.privilege_level),
        "memory_regions": list(cell.memory_regions),
    }


def _run_sec_path(target: Path) -> dict:
    from core.gray_coherence import MythosRace  # type: ignore[import-not-found]

    if not target.exists():
        raise FileNotFoundError(f"SEC scan target does not exist: {target}")
    findings = MythosRace().scan_path(str(target))
    records = []
    for finding in findings:
        proof = finding.proof
        alpha = proof.source_2cell
        beta = proof.target_2cell
        records.append(
            _record(
                domain="sec",
                key=[
                    "gray_gap",
                    finding.gap_type.value,
                    alpha.label,
                    beta.label,
                    str(target),
                ],
                verdict="CLASH",
                policy="komposos-sec.mythos-race.v1",
                sources=[f"alpha:{alpha.label}", f"beta:{beta.label}"],
                score=float(finding.severity),
                reason=proof.gap_location or finding.description,
                evidence={
                    "vulnerability_class": finding.vuln_class,
                    "gap_type": finding.gap_type.value,
                    "location": finding.location,
                    "mitre_id": finding.mitre_id,
                    "description": finding.description,
                    "remediation": finding.remediation,
                    "critical": bool(finding.is_critical),
                    "chainable": bool(finding.is_chainable),
                    "proof": {
                        "alpha": _two_cell_payload(alpha),
                        "beta": _two_cell_payload(beta),
                        "components": {
                            key: _two_cell_payload(value)
                            for key, value in proof.components.items()
                        },
                        "gap_location": proof.gap_location,
                        "gray_tensor_witness": proof.gray_tensor_witness,
                    },
                },
            )
        )
    return {
        "protocol": PROTOCOL,
        "domain": "sec",
        "repo_checker": "core.gray_coherence.MythosRace",
        "records": records,
        "truth_clashes": [],
        "mode": "path",
        "target_path": str(target.resolve()),
        "finding_count": len(findings),
        "critical_count": sum(finding.is_critical for finding in findings),
        "chainable_count": sum(finding.is_chainable for finding in findings),
    }


def run_sec(request: dict | None = None) -> dict:
    """Exercise KOMPOSOS-SEC's real Gray checker on explicit path pairs."""
    request = dict(request or {})
    mode = request.get("mode", "fixture")
    if mode == "path":
        return _run_sec_path(Path(request["target_path"]))
    if mode != "fixture":
        raise ValueError(f"unsupported SEC mode: {mode!r}")
    from core.gray_coherence import (  # type: ignore[import-not-found]
        GrayCategoryLayer,
        SEVERITY_WEIGHT,
        TwoCellProxy,
    )

    fixtures = [
        (
            "safe_parallel_paths",
            dict(source_morphism="input", target_morphism="output", label="safe_a", confidence=0.95),
            dict(source_morphism="input", target_morphism="output", label="safe_b", confidence=0.95),
            "none",
        ),
        (
            "privilege_boundary",
            dict(source_morphism="request", target_morphism="read", label="user_path", confidence=0.9, privilege_level=0),
            dict(source_morphism="request", target_morphism="read", label="ring0_path", confidence=0.9, privilege_level=2),
            "privilege_non_commute",
        ),
        (
            "shared_region_lifetime",
            dict(source_morphism="alloc", target_morphism="read", label="live_path", confidence=0.95, memory_regions=("buf",)),
            dict(source_morphism="free", target_morphism="read", label="stale_path", confidence=0.45, memory_regions=("buf",)),
            "lifetime_violation",
        ),
        (
            "missing_synchronization",
            dict(source_morphism="shared", target_morphism="write_a", label="thread_a", confidence=0.6),
            dict(source_morphism="shared", target_morphism="write_b", label="thread_b", confidence=0.6),
            "modification_missing",
        ),
    ]

    layer = GrayCategoryLayer()
    records = []
    truth = []
    observed_gap_types = {}
    for key, alpha_data, beta_data, expected_gap in fixtures:
        alpha = TwoCellProxy(**alpha_data)
        beta = TwoCellProxy(**beta_data)
        modification = layer.check_modification_coherence(alpha, beta)
        gap = modification.gap_type.value
        observed_gap_types[key] = gap
        verdict = "AGREE" if modification.is_coherent else "CLASH"
        if verdict == "CLASH":
            truth.append(["gray_modification", key])
        records.append(
            _record(
                domain="sec",
                key=["gray_modification", key],
                verdict=verdict,
                policy="komposos-sec.gray-coherence.v1",
                sources=[alpha.label, beta.label],
                score=float(SEVERITY_WEIGHT[modification.gap_type]),
                reason=(
                    "coherent modification witness exists"
                    if modification.is_coherent
                    else modification.gap_location
                ),
                evidence={
                    "native_gap_type": gap,
                    "expected_gap_type": expected_gap,
                    "gray_tensor_witness": modification.gray_tensor_witness,
                    "alpha": alpha_data,
                    "beta": beta_data,
                },
            )
        )

    return {
        "protocol": PROTOCOL,
        "domain": "sec",
        "repo_checker": "core.gray_coherence.GrayCategoryLayer",
        "records": records,
        "truth_clashes": truth,
        "observed_gap_types": observed_gap_types,
        "mode": "fixture",
    }


_CHEM_COMPONENT_SCORES = (
    "ion_transport",
    "electrochemical_stability",
    "interface_compatibility",
    "mechanical_compatibility",
    "degradation_penalty",
)


def _chem_records(workflow) -> list[dict]:
    """Preserve CHEM's native interface and Gray-coherence verdicts."""
    payload = workflow.to_dict()
    scores = payload.get("scores", {})
    zfc = scores.get("zfc") if isinstance(scores.get("zfc"), dict) else {}
    ensemble = (
        scores.get("ensemble") if isinstance(scores.get("ensemble"), dict) else {}
    )
    gray = (
        ensemble.get("gray_coherence")
        if isinstance(ensemble.get("gray_coherence"), dict)
        else {}
    )
    material_a = str(payload["material_a"])
    material_b = str(payload["material_b"])
    material_domain = str(payload["domain"])
    viable = bool(payload["viable"])
    calibrated = payload.get("calibrated_probability")
    score = float(calibrated) if calibrated is not None else float(payload["total"])
    vetoes = list(zfc.get("veto_constraints") or [])
    if viable:
        reason = f"native compatibility workflow judged the interface viable (p={score:.4f})"
    elif vetoes:
        reason = (
            "native compatibility workflow judged the interface non-viable; "
            f"constraint vetoes: {', '.join(vetoes)}"
        )
    else:
        reason = (
            "native compatibility workflow judged the interface non-viable "
            f"(p={score:.4f})"
        )

    pair_sources = [f"material:{material_a}", f"material:{material_b}"]
    interface = _record(
        domain="chem",
        key=["interface", material_domain, material_a, material_b],
        verdict="AGREE" if viable else "CLASH",
        policy="komposos-iv-chem.interface-compatibility.v1",
        sources=pair_sources,
        score=score,
        reason=reason,
        evidence={
            "native_viable": viable,
            "raw_total": float(payload["total"]),
            "calibrated_probability": calibrated,
            "component_scores": {
                name: float(scores[name])
                for name in _CHEM_COMPONENT_SCORES
                if isinstance(scores.get(name), (int, float))
            },
            "context": scores.get("context", {}),
            "calibration": scores.get("calibration", {}),
            "typed_morphism": scores.get("typed_morphism"),
            "typed_morphism_adjustment": scores.get("typed_morphism_adjustment"),
            "zfc": zfc,
            "zfc_input_contract": (
                "run_zfc_summary derives logical constraints from the domain "
                "bridge's score_all output; it is not an independent measurement"
            ),
            "ensemble": ensemble,
            "md_results": payload.get("md_results"),
        },
    )

    checked = bool(gray.get("checked"))
    coherent = bool(gray.get("coherent")) if checked else False
    if not checked:
        coherence_verdict = "AMBIGUOUS"
        coherence_reason = str(gray.get("reason") or "native Gray coherence was not checked")
    elif coherent:
        coherence_verdict = "AGREE"
        coherence_reason = str(gray.get("reason") or "native strategy paths are coherent")
    else:
        coherence_verdict = "CLASH"
        coherence_reason = str(
            gray.get("reason") or "native strategy paths contain coherence gaps"
        )
    votes = ensemble.get("votes") if isinstance(ensemble.get("votes"), list) else []
    strategy_sources = sorted(
        {
            f"strategy:{vote['strategy']}"
            for vote in votes
            if isinstance(vote, dict) and vote.get("strategy")
        }
    )
    coherence_score = gray.get("max_gap_severity")
    if not isinstance(coherence_score, (int, float)):
        coherence_score = None
    coherence = _record(
        domain="chem",
        key=["reasoning_coherence", material_domain, material_a, material_b],
        verdict=coherence_verdict,
        policy="komposos-iv-chem.gray-coherence.v1",
        sources=strategy_sources,
        score=float(coherence_score) if coherence_score is not None else None,
        reason=coherence_reason,
        evidence={
            "gray_coherence": gray,
            "strategy_votes": [
                {
                    key: vote.get(key)
                    for key in (
                        "strategy",
                        "score",
                        "compatible",
                        "confidence",
                        "reason",
                    )
                }
                for vote in votes
                if isinstance(vote, dict)
            ],
        },
    )
    return [interface, coherence]


def run_chem(request: dict | None = None) -> dict:
    """Run CHEM's shared native compatibility workflow without rejudging it."""
    from oracle.compatibility_service import (  # type: ignore[import-not-found]
        run_compatibility_workflow,
    )

    request = dict(request or {})
    mode = request.pop("mode", "fixture")
    if mode == "fixture":
        pairs = [
            {"material_a": "NMC811", "material_b": "LLZO", "domain": "battery"},
            {"material_a": "NMC811", "material_b": "Li3PS4", "domain": "battery"},
        ]
        truth = [
            ["interface", "battery", "NMC811", "Li3PS4"],
            ["reasoning_coherence", "battery", "NMC811", "Li3PS4"],
        ]
    elif mode == "pair":
        pairs = [request]
        truth = []
    else:
        raise ValueError(f"unsupported CHEM mode: {mode!r}")

    records = []
    resolved_pairs = []
    for pair in pairs:
        workflow = run_compatibility_workflow(**pair)
        records.extend(_chem_records(workflow))
        resolved_pairs.append(
            {
                "material_a": workflow.material_a,
                "material_b": workflow.material_b,
                "domain": workflow.domain,
            }
        )
    return {
        "protocol": PROTOCOL,
        "domain": "chem",
        "repo_checker": "oracle.compatibility_service.run_compatibility_workflow",
        "records": records,
        "truth_clashes": truth,
        "mode": mode,
        "pairs": resolved_pairs,
        "pair_count": len(resolved_pairs),
    }


def _silicon_fidelity_records(report, *, label: str, evidence_tier: str) -> list[dict]:
    """Normalize native H0/H1 and trust-gated per-net fidelity findings."""
    from domains.silicon.coherence_trust import (  # type: ignore[import-not-found]
        trust_fidelity_divergences,
    )

    pair_agreement = {
        key: float(value) for key, value in report.pair_agreement.items()
    }
    view_names = sorted(
        {
            view_name
            for pair in pair_agreement
            for view_name in pair.split("~")
        }
    ) or ["verilog", "def", "spef"]
    disagreements = {
        key: list(value) for key, value in report.disagreements.items()
    }
    min_agreement = min(pair_agreement.values(), default=1.0)
    global_record = _record(
        domain="silicon",
        key=["fidelity", label, "artifact_nerve"],
        verdict="AGREE" if report.coherent else "CLASH",
        policy="komposos-silicon.fidelity-coherence.v1",
        sources=[f"view:{name}" for name in view_names],
        score=float(1.0 - min_agreement),
        reason=(
            "native artifact nerve is connected with no cyclic obstruction"
            if report.coherent
            else (
                "native artifact nerve has a coherence obstruction "
                f"(H0={report.h0_dimension}, H1={report.h1_dimension})"
            )
        ),
        evidence={
            "evidence_tier": evidence_tier,
            "n_common_nets": int(report.n_common_nets),
            "coherent_nets": int(report.coherent_nets),
            "pair_agreement": pair_agreement,
            "disagreements": disagreements,
            "h0_dimension": int(report.h0_dimension),
            "h1_dimension": int(report.h1_dimension),
            "h1_support": [list(item) for item in report.h1_support],
            "native_coherent": bool(report.coherent),
            "scope_note": (
                "DEF and SPEF are correlated post-route views; this is tool-artifact "
                "coherence, not independent physical replication"
            ),
        },
    )
    records = [global_record]
    for verdict in trust_fidelity_divergences(
        report.disagreements, report.n_common_nets
    ):
        witness_pairs = sorted(
            pair
            for pair, nets in report.disagreements.items()
            if verdict.item in nets
        )
        mapped = "CLASH" if verdict.status == "TRUSTED" else "AMBIGUOUS"
        records.append(
            _record(
                domain="silicon",
                key=["fidelity", label, "net", verdict.item],
                verdict=mapped,
                policy="komposos-silicon.fidelity-trust.v1",
                sources=[f"view_pair:{pair}" for pair in witness_pairs],
                score=float(verdict.corroboration),
                reason=verdict.reason,
                evidence={
                    "native_status": verdict.status,
                    "corroboration": float(verdict.corroboration),
                    "n_witnesses": int(verdict.n_witnesses),
                    "n_specific": int(verdict.n_specific),
                    "grounded": bool(verdict.grounded),
                    "evidence_tier": verdict.tier,
                    "support": list(verdict.support),
                    "witness_pairs": witness_pairs,
                    "mapping_note": (
                        "TRUSTED obstruction maps to CLASH; UNCORROBORATED or "
                        "HOLLOW maps to AMBIGUOUS rather than a defect claim"
                    ),
                },
            )
        )
    return records


def _silicon_dp_records(report, trust_verdicts, *, label: str, evidence_tier: str) -> list[dict]:
    """Normalize native two-colorability and corroborated conflict regions."""
    method_agreement = bool(report.colorable) == (float(report.frustration) < 1e-6)
    records = [
        _record(
            domain="silicon",
            key=["double_patterning", label, "layer"],
            verdict="AGREE" if report.colorable else "CLASH",
            policy="komposos-silicon.double-patterning.v1",
            sources=["method:bfs_z2", "method:signless_laplacian"],
            score=float(report.frustration),
            reason=(
                "native conflict graph is two-colorable"
                if report.colorable
                else (
                    "native conflict graph contains odd-cycle conflicts "
                    f"({report.n_native_conflicts} localized edge(s))"
                )
            ),
            evidence={
                "evidence_tier": evidence_tier,
                "design": report.design,
                "distance_dbu": float(report.distance),
                "n_features": int(report.n_features),
                "n_conflict_edges": int(report.n_conflict_edges),
                "colorable": bool(report.colorable),
                "n_native_conflicts": int(report.n_native_conflicts),
                "spectral_frustration": float(report.frustration),
                "method_agreement": method_agreement,
                "native_examples": [list(pair) for pair in report.native_examples],
                "scope_note": (
                    "structural mask-decomposability result; not foundry-measured EPE"
                ),
            },
        )
    ]
    for verdict in trust_verdicts:
        mapped = "CLASH" if verdict.status == "TRUSTED" else "AMBIGUOUS"
        records.append(
            _record(
                domain="silicon",
                key=["double_patterning", label, "component", verdict.item],
                verdict=mapped,
                policy="komposos-silicon.double-patterning-trust.v1",
                sources=[
                    "method:bfs_z2",
                    "method:signless_laplacian",
                    "rule:openmpl_distance",
                ],
                score=float(verdict.corroboration),
                reason=verdict.reason,
                evidence={
                    "native_status": verdict.status,
                    "corroboration": float(verdict.corroboration),
                    "n_witnesses": int(verdict.n_witnesses),
                    "n_specific": int(verdict.n_specific),
                    "grounded": bool(verdict.grounded),
                    "evidence_tier": verdict.tier,
                    "support": list(verdict.support),
                    "mapping_note": (
                        "TRUSTED obstruction maps to CLASH; UNCORROBORATED or "
                        "HOLLOW maps to AMBIGUOUS"
                    ),
                },
            )
        )
    return records


def _silicon_material_record(verdict) -> dict:
    """Preserve the semiconductor physics -> COG -> HonestyGate result."""
    native = str(verdict.status)
    mapped = {"AGREE": "AGREE", "REJECT": "CLASH"}.get(native, "AMBIGUOUS")
    return _record(
        domain="silicon",
        key=["material_interface", verdict.sc_a, verdict.sc_b],
        verdict=mapped,
        policy="komposos-silicon.material-interface.v1",
        sources=[f"material:{verdict.sc_a}", f"material:{verdict.sc_b}"],
        score=float(verdict.composite),
        reason="; ".join(verdict.reasons) or f"native status {native}",
        evidence={
            "native_status": native,
            "composite": float(verdict.composite),
            "viable": bool(verdict.viable),
            "cog_status": verdict.cog_status,
            "honesty_checked": bool(verdict.honesty_checked),
            "grounded": bool(verdict.grounded),
            "persisted": bool(verdict.persisted),
            "reasons": list(verdict.reasons),
            "mapping_note": (
                "native AGREE maps to AGREE; physics REJECT maps to CLASH; "
                "HOLLOW maps to AMBIGUOUS because it is an evidence refusal"
            ),
        },
    )


def run_silicon(request: dict | None = None) -> dict:
    """Run SILICON's native coherence, manufacturability, or material policy."""
    request = dict(request or {})
    mode = request.pop("mode", "fixture")
    records = []
    truth = []
    metadata = {}

    if mode == "fixture":
        from domains.silicon.coherence_trust import (  # type: ignore[import-not-found]
            trust_dp_conflicts,
        )
        from domains.silicon.dp_conflict import (  # type: ignore[import-not-found]
            _report,
            build_conflict_graph,
        )
        from domains.silicon.fidelity_coherence import (  # type: ignore[import-not-found]
            fidelity_coherence,
        )
        from domains.silicon.material_bridge import (  # type: ignore[import-not-found]
            verdict_for_interface,
        )

        def view(names):
            return {
                name: frozenset({(name, "A"), (name, "B")})
                for name in names
            }

        clean = view(["A", "B", "C", "D"])
        records.extend(
            _silicon_fidelity_records(
                fidelity_coherence(clean, dict(clean), dict(clean)),
                label="fixture_clean",
                evidence_tier="synthetic_fixture",
            )
        )
        cyclic = fidelity_coherence(
            view(["A", "B", "C", "D"]),
            view(["A", "B", "C", "E"]),
            view(["A", "B", "D", "E"]),
            agree_threshold=0.75,
        )
        records.extend(
            _silicon_fidelity_records(
                cyclic,
                label="fixture_cycle",
                evidence_tier="synthetic_fixture",
            )
        )
        truth.append(["fidelity", "fixture_cycle", "artifact_nerve"])

        path_names, path_adj = build_conflict_graph(
            [("a", 0, 0), ("b", 2, 0), ("c", 4, 0), ("d", 6, 0)],
            distance=2.5,
        )
        path_report = _report(path_names, path_adj, 2.5, "fixture_path")
        records.extend(
            _silicon_dp_records(
                path_report, [], label="fixture_path", evidence_tier="synthetic_fixture"
            )
        )
        tri_names, tri_adj = build_conflict_graph(
            [("x", 0, 0), ("y", 0, 1), ("z", 1, 0)],
            distance=1.5,
        )
        tri_report = _report(tri_names, tri_adj, 1.5, "fixture_triangle")
        tri_trust = trust_dp_conflicts(tri_names, tri_adj)
        records.extend(
            _silicon_dp_records(
                tri_report,
                tri_trust,
                label="fixture_triangle",
                evidence_tier="synthetic_fixture",
            )
        )
        truth.append(["double_patterning", "fixture_triangle", "layer"])
        truth.extend(
            ["double_patterning", "fixture_triangle", "component", verdict.item]
            for verdict in tri_trust
            if verdict.status == "TRUSTED"
        )

        context = ["GaN", "AlGaN", "GaAs", "Si"]
        good = verdict_for_interface("GaN", "AlGaN", context=context)
        bad = verdict_for_interface("GaN", "GaAs", context=context)
        records.extend(
            [_silicon_material_record(good), _silicon_material_record(bad)]
        )
        truth.append(["material_interface", "GaN", "GaAs"])
        metadata = {"fixture_sections": ["fidelity", "double_patterning", "material"]}
        checker = (
            "domains.silicon.fidelity_coherence / dp_conflict / material_bridge"
        )
    elif mode == "fidelity_files":
        from domains.silicon.fidelity_coherence import (  # type: ignore[import-not-found]
            def_view,
            fidelity_coherence,
            spef_view,
            vcd_view,
            verilog_view,
        )

        v = verilog_view(request["verilog_path"])
        d, _ = def_view(
            request["def_path"], request["spef_path"], request.get("lef_path")
        )
        s = spef_view(request["spef_path"])
        vcd = vcd_view(request["vcd_path"]) if request.get("vcd_path") else None
        report = fidelity_coherence(
            v,
            d,
            s,
            vcd=vcd,
            agree_threshold=float(request.get("agree_threshold", 0.75)),
        )
        records.extend(
            _silicon_fidelity_records(
                report,
                label=Path(request["def_path"]).stem,
                evidence_tier="unverified_artifact",
            )
        )
        metadata = {
            "input_files": {
                key: value for key, value in request.items() if key.endswith("_path")
            },
            "view_sizes": {
                "verilog": len(v),
                "def": len(d),
                "spef": len(s),
                **({"vcd": len(vcd)} if vcd is not None else {}),
            },
        }
        checker = "domains.silicon.fidelity_coherence.fidelity_coherence"
    elif mode == "dp_gds":
        from domains.silicon.coherence_trust import (  # type: ignore[import-not-found]
            trust_dp_conflicts,
        )
        from domains.silicon.dp_conflict import (  # type: ignore[import-not-found]
            analyze_gds,
            build_conflict_graph_bbox,
        )
        from domains.silicon.gds import gds_features  # type: ignore[import-not-found]

        report = analyze_gds(
            request["gds_path"],
            int(request["layer"]),
            float(request["distance"]),
            design=request.get("design", Path(request["gds_path"]).stem),
            cell=request.get("cell"),
            flatten=bool(request.get("flatten", False)),
            force_flat=bool(request.get("force_flat", False)),
        )
        features = gds_features(
            request["gds_path"],
            int(request["layer"]),
            request.get("cell"),
            flatten=bool(request.get("flatten", False)),
        )
        names, adj = build_conflict_graph_bbox(features, float(request["distance"]))
        trust = trust_dp_conflicts(names, adj)
        label = f"{Path(request['gds_path']).stem}:L{request['layer']}"
        records.extend(
            _silicon_dp_records(
                report, trust, label=label, evidence_tier="structural_only"
            )
        )
        metadata = {
            "gds_path": request["gds_path"],
            "layer": int(request["layer"]),
            "distance": float(request["distance"]),
            "flatten": bool(request.get("flatten", False)),
            "trusted_regions": sum(item.status == "TRUSTED" for item in trust),
            "uncorroborated_regions": sum(
                item.status == "UNCORROBORATED" for item in trust
            ),
        }
        checker = "domains.silicon.dp_conflict.analyze_gds"
    elif mode == "material_pair":
        from domains.silicon.material_bridge import (  # type: ignore[import-not-found]
            verdict_for_interface,
        )

        verdict = verdict_for_interface(
            request["material_a"],
            request["material_b"],
            context=request.get("context") or None,
        )
        records.append(_silicon_material_record(verdict))
        metadata = {"native_status": verdict.status}
        checker = "domains.silicon.material_bridge.verdict_for_interface"
    else:
        raise ValueError(f"unsupported SILICON mode: {mode!r}")

    return {
        "protocol": PROTOCOL,
        "domain": "silicon",
        "repo_checker": checker,
        "records": records,
        "truth_clashes": truth,
        "mode": mode,
        "record_count": len(records),
        **metadata,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("domain", choices=("grid", "sec", "chem", "silicon"))
    parser.add_argument("--repo", required=True)
    parser.add_argument("--request-json", default="{}")
    args = parser.parse_args(argv)

    repo = Path(args.repo).resolve()
    if not repo.is_dir():
        parser.error(f"repository does not exist: {repo}")
    sys.path.insert(0, str(repo))
    try:
        request = json.loads(args.request_json)
    except json.JSONDecodeError as exc:
        parser.error(f"invalid request JSON: {exc}")
    if not isinstance(request, dict):
        parser.error("request JSON must be an object")
    if args.domain == "grid":
        payload = run_grid(request)
    elif args.domain == "sec":
        payload = run_sec(request)
    elif args.domain == "chem":
        payload = run_chem(request)
    else:
        payload = run_silicon(request)
    # ASCII escaping keeps this protocol stable on Windows consoles whose
    # inherited code page cannot encode the Gray witness symbol.
    print(json.dumps(payload, ensure_ascii=True, allow_nan=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
