# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""Falsifiable wiring result for all production-shaped repository adapters."""

from __future__ import annotations

from pathlib import Path

from noesis.seam.external import repository_path, run_external


_ROOT = Path(__file__).resolve().parents[2]
_SEC_TARGET = _ROOT / "tests" / "fixtures" / "sec_scan_target.py"


def _precision_recall(flagged: set[tuple], truth: set[tuple]) -> tuple[float, float]:
    true_positive = len(flagged & truth)
    precision = true_positive / len(flagged) if flagged else (1.0 if not truth else 0.0)
    recall = true_positive / len(truth) if truth else 1.0
    return precision, recall


def _silicon_contract() -> dict:
    root = repository_path("silicon")
    base = root / "domains" / "silicon" / "data" / "orfs_gcd" / "results" / "base"
    lef = root / "domains" / "silicon" / "data" / "openlane" / "Nangate45.lef"
    required = {
        "verilog_path": base / "6_final.v",
        "def_path": base / "6_final.def",
        "spef_path": base / "6_final.spef",
        "lef_path": lef,
    }
    gds = base / "6_final.gds"
    if all(path.is_file() for path in required.values()) and gds.is_file():
        fidelity = run_external(
            "silicon",
            request={
                "mode": "fidelity_files",
                **{key: str(path) for key, path in required.items()},
            },
            timeout=60.0,
        )
        dp = run_external(
            "silicon",
            request={
                "mode": "dp_gds",
                "gds_path": str(gds),
                "layer": 13,
                "distance": 700.0,
                "design": "orfs_gcd",
            },
            timeout=60.0,
        )
        source = "repository_artifacts"
        (fidelity_global,) = [
            verdict
            for verdict in fidelity.verdicts
            if verdict.policy == "komposos-silicon.fidelity-coherence.v1"
        ]
        (dp_global,) = [
            verdict
            for verdict in dp.verdicts
            if verdict.policy == "komposos-silicon.double-patterning.v1"
        ]
        fidelity_findings = [
            verdict
            for verdict in fidelity.verdicts
            if verdict.policy == "komposos-silicon.fidelity-trust.v1"
        ]
        dp_regions = [
            verdict
            for verdict in dp.verdicts
            if verdict.policy == "komposos-silicon.double-patterning-trust.v1"
        ]
    else:
        fixture = run_external("silicon")
        source = "fixture"
        (fidelity_global,) = [
            verdict
            for verdict in fixture.verdicts
            if verdict.key == ("fidelity", "fixture_cycle", "artifact_nerve")
        ]
        (dp_global,) = [
            verdict
            for verdict in fixture.verdicts
            if verdict.key == ("double_patterning", "fixture_triangle", "layer")
        ]
        fidelity_findings = [
            verdict
            for verdict in fixture.verdicts
            if verdict.policy == "komposos-silicon.fidelity-trust.v1"
        ]
        dp_regions = [
            verdict
            for verdict in fixture.verdicts
            if verdict.policy == "komposos-silicon.double-patterning-trust.v1"
        ]

    return {
        "source": source,
        "artifact_hashes_validated": False,
        "fidelity_verdict": fidelity_global.verdict,
        "h0_dimension": fidelity_global.evidence["h0_dimension"],
        "h1_dimension": fidelity_global.evidence["h1_dimension"],
        "pair_agreement": fidelity_global.evidence["pair_agreement"],
        "trusted_net_divergences": sum(
            verdict.verdict == "CLASH" for verdict in fidelity_findings
        ),
        "ambiguous_net_divergences": sum(
            verdict.verdict == "AMBIGUOUS" for verdict in fidelity_findings
        ),
        "fidelity_evidence_tier": fidelity_global.evidence["evidence_tier"],
        "dp_verdict": dp_global.verdict,
        "dp_native_conflicts": dp_global.evidence["n_native_conflicts"],
        "dp_method_agreement": dp_global.evidence["method_agreement"],
        "trusted_dp_regions": sum(
            verdict.verdict == "CLASH" for verdict in dp_regions
        ),
        "ambiguous_dp_regions": sum(
            verdict.verdict == "AMBIGUOUS" for verdict in dp_regions
        ),
        "dp_evidence_tier": dp_global.evidence["evidence_tier"],
    }


def run() -> dict:
    grid = run_external("grid", request={"mode": "pipeline_fixture"})
    level0_flagged = {
        verdict.key
        for verdict in grid.verdicts
        if verdict.verdict == "CLASH" and verdict.key[0] == "level0"
    }
    precision, recall = _precision_recall(level0_flagged, set(grid.truth_clashes))
    level1_clashes = sum(
        verdict.verdict == "CLASH" and verdict.key[0] == "level1"
        for verdict in grid.verdicts
    )
    (sheaf,) = [
        verdict
        for verdict in grid.verdicts
        if verdict.policy == "komposos-grid.sheaf-audit.v1"
    ]

    sec = run_external(
        "sec",
        request={"mode": "path", "target_path": str(_SEC_TARGET)},
    )
    chem = run_external(
        "chem",
        request={
            "mode": "pair",
            "material_a": "NMC811",
            "material_b": "Li3PS4",
            "domain": "battery",
        },
    )
    (chem_interface,) = [
        verdict
        for verdict in chem.verdicts
        if verdict.policy == "komposos-iv-chem.interface-compatibility.v1"
    ]
    (chem_coherence,) = [
        verdict
        for verdict in chem.verdicts
        if verdict.policy == "komposos-iv-chem.gray-coherence.v1"
    ]
    silicon = _silicon_contract()
    return {
        "grid": {
            "level0_precision": precision,
            "level0_recall": recall,
            "crosswalk_merges": grid.metadata["crosswalk_merges"],
            "level1_clashes": level1_clashes,
            "sheaf_verdict": sheaf.verdict,
            "sheaf_energy_leak": sheaf.score,
            "stages": grid.metadata["stages"],
        },
        "sec": {
            "finding_count": sec.metadata["finding_count"],
            "gap_types": [verdict.evidence["gap_type"] for verdict in sec.verdicts],
            "all_have_proofs": all(
                bool(verdict.evidence.get("proof")) for verdict in sec.verdicts
            ),
        },
        "chem": {
            "interface_verdict": chem_interface.verdict,
            "calibrated_probability": chem_interface.evidence[
                "calibrated_probability"
            ],
            "zfc_vetoes": chem_interface.evidence["zfc"]["veto_constraints"],
            "zfc_input_contract": chem_interface.evidence["zfc_input_contract"],
            "coherence_verdict": chem_coherence.verdict,
            "gray_gap_count": chem_coherence.evidence["gray_coherence"]["gap_count"],
        },
        "silicon": silicon,
    }


def main() -> int:
    result = run()
    grid, sec, chem, silicon = (
        result["grid"],
        result["sec"],
        result["chem"],
        result["silicon"],
    )
    print("PRODUCTION-SHAPED ADAPTER CONTRACT")  # noqa: T201
    print(  # noqa: T201
        "GRID  "
        f"level0 P/R={grid['level0_precision']:.2f}/{grid['level0_recall']:.2f}; "
        f"stages={','.join(grid['stages'])}; "
        f"crosswalks={grid['crosswalk_merges']}; "
        f"level1 clashes={grid['level1_clashes']}; "
        f"sheaf={grid['sheaf_verdict']} leak={grid['sheaf_energy_leak']:.4g}"
    )
    print(  # noqa: T201
        "SEC   "
        f"findings={sec['finding_count']}; "
        f"gap_types={','.join(sec['gap_types'])}; "
        f"proofs={'yes' if sec['all_have_proofs'] else 'no'}"
    )
    print(  # noqa: T201
        "CHEM  "
        f"interface={chem['interface_verdict']} "
        f"p={chem['calibrated_probability']:.4f}; "
        f"zfc_vetoes={','.join(chem['zfc_vetoes'])}; "
        f"strategy_coherence={chem['coherence_verdict']} "
        f"gaps={chem['gray_gap_count']}"
    )
    print(  # noqa: T201
        "SILICON "
        f"source={silicon['source']}; "
        f"fidelity={silicon['fidelity_verdict']} "
        f"H0/H1={silicon['h0_dimension']}/{silicon['h1_dimension']} "
        f"trusted_nets={silicon['trusted_net_divergences']}; "
        f"DP={silicon['dp_verdict']} "
        f"native_conflicts={silicon['dp_native_conflicts']} "
        f"trusted_regions={silicon['trusted_dp_regions']}"
    )
    ok = (
        grid["level0_precision"] == 1.0
        and grid["level0_recall"] == 1.0
        and grid["stages"] == ["level0", "level1", "sheaf"]
        and grid["crosswalk_merges"] >= 1
        and grid["sheaf_verdict"] in {"AGREE", "CLASH"}
        and sec["finding_count"] == 1
        and sec["gap_types"] == ["privilege_non_commute"]
        and sec["all_have_proofs"]
        and chem["interface_verdict"] == "CLASH"
        and chem["calibrated_probability"] < 0.5
        and chem["zfc_vetoes"] == ["electrochemical_stability_veto"]
        and chem["coherence_verdict"] == "CLASH"
        and chem["gray_gap_count"] > 0
        and silicon["fidelity_verdict"] in {"AGREE", "CLASH"}
        and silicon["h0_dimension"] >= 0
        and silicon["h1_dimension"] >= 0
        and silicon["dp_verdict"] in {"AGREE", "CLASH"}
        and silicon["dp_method_agreement"]
        and silicon["fidelity_evidence_tier"]
        in {"unverified_artifact", "synthetic_fixture"}
        and silicon["dp_evidence_tier"]
        in {"structural_only", "synthetic_fixture"}
    )
    print()  # noqa: T201
    print(  # noqa: T201
        "This grades adapter wiring on fixtures, one curated CHEM pair, and supplied "
        "SILICON tool artifacts when present. It is not a federal-data, vulnerability-"
        "detection, foundry-signoff, fabricated-silicon, or laboratory result."
    )
    print("PASS" if ok else "FAIL")  # noqa: T201
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
