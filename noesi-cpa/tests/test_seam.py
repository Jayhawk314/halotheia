# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""Tests for the shared seam ledger and repository-native adapters."""

from __future__ import annotations

import json
from pathlib import Path
from uuid import uuid4

import pytest

from noesis.seam.checker import ClashChecker
from noesis.seam.external import normalize_request, repository_path, run_external
from noesis.seam.first_result import run as synthetic_result
from noesis.seam.host import run as run_host
from noesis.seam.model import Reading
from noesis.seam.production_result import run as production_result
from noesis.seam.repository_result import evaluate
from noesis.seam.verdict import SeamVerdict


def test_synthetic_numeric_policy_still_beats_merged_control() -> None:
    rows = synthetic_result()
    assert len(rows) == 3
    for row in rows:
        assert row["proper"]["precision"] >= 0.9
        assert row["proper"]["recall"] >= 0.9
        assert row["naive"]["recall"] <= row["proper"]["recall"] - 0.5


def test_duplicate_source_refuses_as_ambiguous() -> None:
    key = ("asset", 1)
    readings = [
        Reading("a", key, 1.0),
        Reading("a", key, 1.1),
        Reading("b", key, 1.0),
    ]
    verdicts = ClashChecker(sources=("a", "b")).check(readings)
    assert len(verdicts) == 1
    assert verdicts[0].verdict == "AMBIGUOUS"
    assert "duplicate" in verdicts[0].reason


def test_unknown_source_refuses_as_ambiguous() -> None:
    key = ("asset", 2)
    verdicts = ClashChecker(sources=("a", "b")).check(
        [Reading("a", key, 1.0), Reading("c", key, 1.0)]
    )
    assert [verdict.verdict for verdict in verdicts] == ["AMBIGUOUS"]


def test_reading_rejects_nonfinite_or_nonpositive_values() -> None:
    with pytest.raises(ValueError):
        Reading("a", ("k",), float("nan"))
    with pytest.raises(ValueError):
        Reading("a", ("k",), 1.0, scale=0.0)


def test_canonical_receipt_is_stable_and_tamper_evident() -> None:
    verdict = SeamVerdict(
        domain="grid",
        key=("plant", "42", "net_generation_mwh"),
        verdict="CLASH",
        policy="test.v1",
        sources=("a", "b"),
        score=0.5,
        reason="sources disagree",
        evidence={"a": 100.0, "b": 200.0},
    )
    encoded = verdict.to_dict()
    assert SeamVerdict.from_dict(encoded).receipt_id == verdict.receipt_id
    encoded["reason"] = "altered"
    with pytest.raises(ValueError, match="receipt_id"):
        SeamVerdict.from_dict(encoded)
    encoded = verdict.to_dict()
    encoded["schema_version"] = "future-v99"
    with pytest.raises(ValueError, match="schema"):
        SeamVerdict.from_dict(encoded)


def test_grid_request_validation_refuses_bad_or_missing_inputs() -> None:
    with pytest.raises(ValueError, match="mode"):
        normalize_request("grid", {"mode": "invented"})
    with pytest.raises(ValueError, match="requires egrid_path"):
        normalize_request("grid", {"mode": "files"})
    with pytest.raises(FileNotFoundError, match="input does not exist"):
        normalize_request(
            "grid",
            {
                "mode": "files",
                "egrid_path": "definitely-missing-egrid.xlsx",
                "eia923_path": "definitely-missing-eia923.xlsx",
            },
        )
    with pytest.raises(ValueError, match="unsupported SEC mode"):
        normalize_request("sec", {"mode": "files"})
    with pytest.raises(ValueError, match="requires target_path"):
        normalize_request("sec", {"mode": "path"})
    with pytest.raises(ValueError, match="requires non-empty material_a"):
        normalize_request("chem", {"mode": "pair", "material_b": "LLZO"})
    with pytest.raises(ValueError, match="does not accept pair option"):
        normalize_request("chem", {"mode": "fixture", "material_a": "NMC811"})
    with pytest.raises(ValueError, match="temperature_C must be numeric"):
        normalize_request(
            "chem",
            {
                "mode": "pair",
                "material_a": "NMC811",
                "material_b": "LLZO",
                "temperature_C": "hot",
            },
        )
    with pytest.raises(ValueError, match="requires verilog_path"):
        normalize_request("silicon", {"mode": "fidelity_files"})
    with pytest.raises(ValueError, match="layer must be an integer"):
        normalize_request(
            "silicon",
            {
                "mode": "dp_gds",
                "gds_path": __file__,
                "layer": "13",
                "distance": 700.0,
            },
        )
    with pytest.raises(ValueError, match="requires material_b"):
        normalize_request(
            "silicon", {"mode": "material_pair", "material_a": "GaN"}
        )


def test_grid_pipeline_fixture_preserves_native_stages() -> None:
    if not repository_path("grid").is_dir():
        pytest.skip("GRID sibling repository is not present")
    result = run_external("grid", request={"mode": "pipeline_fixture"})
    assert result.repo.name == "KOMPOSOS-ENRICH"
    assert result.metadata["stages"] == ["level0", "level1", "sheaf"]
    assert result.metadata["crosswalk_merges"] == 1
    policies = {verdict.policy for verdict in result.verdicts}
    assert {
        "komposos-grid.relative-discrepancy.v1",
        "komposos-grid.coverage.v1",
        "komposos-grid.facility-crosswalk.v1",
        "komposos-grid.sheaf-audit.v1",
    } <= policies
    (audit,) = [
        verdict
        for verdict in result.verdicts
        if verdict.policy == "komposos-grid.sheaf-audit.v1"
    ]
    assert audit.verdict == "CLASH"
    assert audit.evidence["offender_count"] > 0
    assert audit.evidence["n_edges"] > 0


def test_production_shaped_adapter_contract_passes() -> None:
    result = production_result()
    assert result["grid"]["level0_precision"] == 1.0
    assert result["grid"]["level0_recall"] == 1.0
    assert result["grid"]["stages"] == ["level0", "level1", "sheaf"]
    assert result["sec"]["gap_types"] == ["privilege_non_commute"]
    assert result["sec"]["all_have_proofs"]
    assert result["chem"]["interface_verdict"] == "CLASH"
    assert result["chem"]["zfc_vetoes"] == ["electrochemical_stability_veto"]
    assert result["chem"]["coherence_verdict"] == "CLASH"
    assert result["chem"]["gray_gap_count"] > 0
    assert result["silicon"]["fidelity_verdict"] in {"AGREE", "CLASH"}
    assert result["silicon"]["dp_verdict"] == "CLASH"
    assert result["silicon"]["dp_method_agreement"]
    assert result["silicon"]["dp_native_conflicts"] > 0


def test_sec_path_scan_preserves_native_gray_proof() -> None:
    if not repository_path("sec").is_dir():
        pytest.skip("SEC sibling repository is not present")
    target = Path("tests/fixtures/sec_scan_target.py")
    result = run_external(
        "sec",
        request={"mode": "path", "target_path": str(target)},
    )
    assert result.metadata["finding_count"] == 1
    assert result.metadata["critical_count"] == 1
    (verdict,) = result.verdicts
    assert verdict.verdict == "CLASH"
    assert verdict.policy == "komposos-sec.mythos-race.v1"
    assert verdict.evidence["gap_type"] == "privilege_non_commute"
    assert verdict.evidence["proof"]["alpha"]["privilege_level"] == 2
    assert verdict.evidence["proof"]["beta"]["privilege_level"] == 0
    assert verdict.evidence["remediation"]


def test_chem_fixture_preserves_native_compatibility_and_reasoning_seams() -> None:
    if not repository_path("chem").is_dir():
        pytest.skip("CHEM sibling repository is not present")
    result = run_external("chem")
    assert result.metadata["pair_count"] == 2
    assert len(result.verdicts) == 4
    by_key = {verdict.key: verdict for verdict in result.verdicts}

    good = by_key[("interface", "battery", "NMC811", "LLZO")]
    assert good.verdict == "AGREE"
    assert good.evidence["native_viable"] is True
    assert good.evidence["calibrated_probability"] == pytest.approx(0.9412)
    assert good.evidence["zfc"]["has_vetoes"] is False

    bad = by_key[("interface", "battery", "NMC811", "Li3PS4")]
    assert bad.verdict == "CLASH"
    assert bad.evidence["native_viable"] is False
    assert bad.evidence["calibrated_probability"] == pytest.approx(0.0714)
    assert bad.evidence["zfc"]["veto_constraints"] == [
        "electrochemical_stability_veto"
    ]
    assert "not an independent measurement" in bad.evidence["zfc_input_contract"]

    gray = by_key[("reasoning_coherence", "battery", "NMC811", "Li3PS4")]
    assert gray.verdict == "CLASH"
    assert gray.evidence["gray_coherence"]["gap_count"] > 0
    assert gray.evidence["strategy_votes"]


def test_silicon_fixture_preserves_three_native_policy_boundaries() -> None:
    if not repository_path("silicon").is_dir():
        pytest.skip("SILICON sibling repository is not present")
    result = run_external("silicon")
    row = evaluate(result)
    assert row["precision"] == 1.0
    assert row["recall"] == 1.0
    assert row["counts"] == {"AGREE": 3, "CLASH": 4, "AMBIGUOUS": 3}
    by_key = {verdict.key: verdict for verdict in result.verdicts}

    clean = by_key[("fidelity", "fixture_clean", "artifact_nerve")]
    cycle = by_key[("fidelity", "fixture_cycle", "artifact_nerve")]
    assert clean.verdict == "AGREE"
    assert cycle.verdict == "CLASH"
    assert cycle.evidence["h0_dimension"] == 1
    assert cycle.evidence["h1_dimension"] == 1
    net_findings = [
        verdict
        for verdict in result.verdicts
        if verdict.policy == "komposos-silicon.fidelity-trust.v1"
    ]
    assert len(net_findings) == 3
    assert all(verdict.verdict == "AMBIGUOUS" for verdict in net_findings)
    assert all(
        verdict.evidence["native_status"] == "UNCORROBORATED"
        for verdict in net_findings
    )

    path = by_key[("double_patterning", "fixture_path", "layer")]
    triangle = by_key[("double_patterning", "fixture_triangle", "layer")]
    assert path.verdict == "AGREE"
    assert triangle.verdict == "CLASH"
    assert triangle.evidence["method_agreement"]
    trusted_regions = [
        verdict
        for verdict in result.verdicts
        if verdict.policy == "komposos-silicon.double-patterning-trust.v1"
    ]
    assert len(trusted_regions) == 1
    assert trusted_regions[0].verdict == "CLASH"
    assert trusted_regions[0].evidence["native_status"] == "TRUSTED"

    assert by_key[("material_interface", "GaN", "AlGaN")].verdict == "AGREE"
    rejected = by_key[("material_interface", "GaN", "GaAs")]
    assert rejected.verdict == "CLASH"
    assert rejected.evidence["native_status"] == "REJECT"
    assert rejected.evidence["persisted"] is False


def test_silicon_real_artifact_modes_preserve_native_evidence_when_present() -> None:
    root = repository_path("silicon")
    base = root / "domains" / "silicon" / "data" / "orfs_gcd" / "results" / "base"
    lef = root / "domains" / "silicon" / "data" / "openlane" / "Nangate45.lef"
    required = [base / "6_final.v", base / "6_final.def", base / "6_final.spef", lef]
    if not all(path.is_file() for path in required) or not (base / "6_final.gds").is_file():
        pytest.skip("SILICON ORFS receipt artifacts are not present")

    fidelity = run_external(
        "silicon",
        request={
            "mode": "fidelity_files",
            "verilog_path": str(base / "6_final.v"),
            "def_path": str(base / "6_final.def"),
            "spef_path": str(base / "6_final.spef"),
            "lef_path": str(lef),
        },
        timeout=60.0,
    )
    (global_fidelity,) = [
        verdict
        for verdict in fidelity.verdicts
        if verdict.policy == "komposos-silicon.fidelity-coherence.v1"
    ]
    assert global_fidelity.verdict == "AGREE"
    assert global_fidelity.evidence["h0_dimension"] == 1
    assert global_fidelity.evidence["h1_dimension"] == 0
    assert all(
        value == pytest.approx(1.0)
        for value in global_fidelity.evidence["pair_agreement"].values()
    )
    assert global_fidelity.evidence["evidence_tier"] == "unverified_artifact"
    assert any(
        verdict.verdict == "CLASH"
        and verdict.policy == "komposos-silicon.fidelity-trust.v1"
        for verdict in fidelity.verdicts
    )

    dp = run_external(
        "silicon",
        request={
            "mode": "dp_gds",
            "gds_path": str(base / "6_final.gds"),
            "layer": 13,
            "distance": 700.0,
            "design": "orfs_gcd",
        },
        timeout=60.0,
    )
    (global_dp,) = [
        verdict
        for verdict in dp.verdicts
        if verdict.policy == "komposos-silicon.double-patterning.v1"
    ]
    assert global_dp.verdict == "CLASH"
    assert global_dp.evidence["n_features"] > 1000
    assert global_dp.evidence["n_native_conflicts"] > 0
    assert global_dp.evidence["method_agreement"]
    assert any(
        verdict.evidence.get("native_status") == "TRUSTED"
        for verdict in dp.verdicts
    )


@pytest.mark.parametrize("domain", ["grid", "sec", "chem", "silicon"])
def test_repository_native_checker_contract(domain: str) -> None:
    if not repository_path(domain).is_dir():
        pytest.skip(f"{domain} sibling repository is not present")
    result = run_external(domain)
    row = evaluate(result)
    assert row["precision"] == 1.0
    assert row["recall"] == 1.0
    assert row["contract_match"]
    assert all(verdict.policy for verdict in result.verdicts)
    assert len({verdict.receipt_id for verdict in result.verdicts}) == len(result.verdicts)


@pytest.mark.asyncio
async def test_living_ledger_writes_one_sec_receipt_per_native_result() -> None:
    if not repository_path("sec").is_dir():
        pytest.skip("SEC sibling repository is not present")
    path = Path("state") / f"test_seam_{uuid4().hex}.jsonl"
    try:
        result = await run_host("sec", receipts_path=path, timeout=15.0)
        assert result["error"] is None
        assert result["counts"] == {"AGREE": 1, "CLASH": 3}
        records = [
            json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()
        ]
        assert len(records) == 4
        assert len({record["receipt_id"] for record in records}) == 4
        assert all(
            record["policy"] == "komposos-sec.gray-coherence.v1"
            for record in records
        )
    finally:
        path.unlink(missing_ok=True)


@pytest.mark.asyncio
async def test_living_grid_pipeline_reaches_crosswalk_and_sheaf_stages() -> None:
    if not repository_path("grid").is_dir():
        pytest.skip("GRID sibling repository is not present")
    path = Path("state") / f"test_grid_pipeline_{uuid4().hex}.jsonl"
    try:
        result = await run_host(
            "grid",
            mode="pipeline_fixture",
            receipts_path=path,
            timeout=15.0,
        )
        assert result["error"] is None
        assert result["mode"] == "pipeline_fixture"
        assert sum(result["counts"].values()) == 160
        assert result["counts"]["CLASH"] >= 9
        records = [
            json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()
        ]
        assert any(
            record["policy"] == "komposos-grid.facility-crosswalk.v1"
            for record in records
        )
        assert any(
            record["policy"] == "komposos-grid.sheaf-audit.v1"
            for record in records
        )
    finally:
        path.unlink(missing_ok=True)


@pytest.mark.asyncio
async def test_living_sec_path_scan_receipts_native_proof() -> None:
    if not repository_path("sec").is_dir():
        pytest.skip("SEC sibling repository is not present")
    path = Path("state") / f"test_sec_path_{uuid4().hex}.jsonl"
    try:
        result = await run_host(
            "sec",
            mode="path",
            target_path="tests/fixtures/sec_scan_target.py",
            receipts_path=path,
            timeout=15.0,
        )
        assert result["error"] is None
        assert result["counts"] == {"CLASH": 1}
        (record,) = [
            json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()
        ]
        assert record["evidence"]["gap_type"] == "privilege_non_commute"
        assert record["evidence"]["proof"]["alpha"]["privilege_level"] == 2
    finally:
        path.unlink(missing_ok=True)


@pytest.mark.asyncio
async def test_living_chem_pair_receipts_native_veto_and_gray_gap() -> None:
    if not repository_path("chem").is_dir():
        pytest.skip("CHEM sibling repository is not present")
    path = Path("state") / f"test_chem_pair_{uuid4().hex}.jsonl"
    try:
        result = await run_host(
            "chem",
            mode="pair",
            material_a="NMC811",
            material_b="Li3PS4",
            material_domain="battery",
            receipts_path=path,
            timeout=15.0,
        )
        assert result["error"] is None
        assert result["counts"] == {"CLASH": 2}
        records = [
            json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()
        ]
        assert len(records) == 2
        interface = next(
            record
            for record in records
            if record["policy"] == "komposos-iv-chem.interface-compatibility.v1"
        )
        assert interface["evidence"]["zfc"]["veto_constraints"] == [
            "electrochemical_stability_veto"
        ]
        coherence = next(
            record
            for record in records
            if record["policy"] == "komposos-iv-chem.gray-coherence.v1"
        )
        assert coherence["evidence"]["gray_coherence"]["gap_count"] > 0
    finally:
        path.unlink(missing_ok=True)


@pytest.mark.asyncio
async def test_living_silicon_material_rejection_is_receipted_as_clash() -> None:
    if not repository_path("silicon").is_dir():
        pytest.skip("SILICON sibling repository is not present")
    path = Path("state") / f"test_silicon_material_{uuid4().hex}.jsonl"
    try:
        result = await run_host(
            "silicon",
            mode="material_pair",
            material_a="GaN",
            material_b="GaAs",
            material_context="GaN,AlGaN,GaAs,Si",
            receipts_path=path,
            timeout=15.0,
        )
        assert result["error"] is None
        assert result["counts"] == {"CLASH": 1}
        (record,) = [
            json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()
        ]
        assert record["policy"] == "komposos-silicon.material-interface.v1"
        assert record["evidence"]["native_status"] == "REJECT"
        assert record["evidence"]["persisted"] is False
    finally:
        path.unlink(missing_ok=True)


@pytest.mark.asyncio
async def test_adapter_failure_is_a_durable_error_receipt() -> None:
    path = Path("state") / f"test_adapter_error_{uuid4().hex}.jsonl"
    try:
        result = await run_host(
            "grid",
            mode="files",
            receipts_path=path,
            timeout=15.0,
        )
        assert "requires egrid_path" in result["error"]
        assert result["counts"] == {"ERROR": 1}
        (record,) = [
            json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()
        ]
        assert record["verdict"] == "ERROR"
        assert record["policy"] == "noesis.repository-adapter.v1"
        assert "requires egrid_path" in record["reason"]
    finally:
        path.unlink(missing_ok=True)
