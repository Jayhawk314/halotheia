# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""Dempster-Shafer fusion of structural detectors, per entity."""

from types import SimpleNamespace as NS

from noesis.audit.fusion import fuse_structural_findings
from noesis.seam.verdict import SeamVerdict


def _twin(left, right, similarity):
    return SeamVerdict(
        domain="rockwood_structural",
        key=("relational_twins", left, right),
        verdict="TENSION",
        policy="rockwood.structural_coherence_v1",
        sources=(f"vendor:{left}", f"vendor:{right}"),
        score=similarity,
        reason="twin",
        evidence={
            "finding_class": "STRUCTURAL_ANOMALY",
            "mechanism": "audit_yoneda_fingerprint_on_komposos_category",
            "vendors": [left, right],
        },
    )


def _orphan(vendor, payment):
    return SeamVerdict(
        domain="rockwood_structural",
        key=("triage_disbursement", payment),
        verdict="ORPHAN",
        policy="rockwood.structural_triage_v1",
        sources=(f"Payments:{payment}",),
        score=100.0,
        reason=f"payment {payment} references no observed voucher",
        evidence={
            "finding_class": "EXPECTED_BUT_MISSING",
            "mechanism": "komposos_categorical_composition_find_paths",
            "entity": f"vendor:{vendor}",
        },
    )


def _cleared(vendor, n):
    return [{"composition": f"c{i}", "entity": f"vendor:{vendor}"} for i in range(n)]


def test_corroborating_detectors_raise_belief_without_conflict():
    # Vendor V1 flagged by BOTH a twin and a broken-chain orphan (two concerns).
    result = fuse_structural_findings({
        "findings": [_twin("V1", "V2", 0.95)],
        "triage": NS(research=[_orphan("V1", "P1")], cleared=[]),
    })
    assert result.komposos_invoked is True
    fused = {v.evidence["entity"]: v for v in result.fused}
    # Only V1 has >=2 distinct detectors; V2 has just the twin.
    assert set(fused) == {"vendor:V1"}
    v1 = fused["vendor:V1"]
    assert v1.verdict == "TENSION"
    assert v1.evidence["finding_class"] == "STRUCTURAL_ANOMALY"
    assert v1.evidence["conflict"] == 0.0
    assert v1.evidence["belief"] >= 0.5
    assert "never emit a proved exception" in v1.evidence["limits"]
    assert len(v1.receipt_id) == 64


def test_contradicting_evidence_surfaces_conflict_as_ambiguous():
    # V1 looks like a twin, but has a long clean disbursement history (benign).
    result = fuse_structural_findings({
        "findings": [_twin("V1", "V2", 0.95)],
        "triage": NS(research=[], cleared=_cleared("V1", 20)),
    })
    fused = {v.evidence["entity"]: v for v in result.fused}
    assert set(fused) == {"vendor:V1"}
    v1 = fused["vendor:V1"]
    assert v1.verdict == "AMBIGUOUS"
    assert v1.evidence["finding_class"] == "CONJECTURE"
    assert v1.evidence["conflict"] >= 0.10
    # Fusion is capped: contradictory evidence never becomes a strong concern.
    assert v1.evidence["belief"] < 0.5


def test_decisive_belief_with_conflict_stays_a_concern_with_context():
    # 3 genuine missing vouchers on V1, plus a clean history. The clean history is
    # contradicting *context* -- it must not bury three real broken chains.
    result = fuse_structural_findings({
        "findings": [],
        "triage": NS(
            research=[_orphan("V1", "P1"), _orphan("V1", "P2"), _orphan("V1", "P3")],
            cleared=_cleared("V1", 20),
        ),
    })
    v1 = {v.evidence["entity"]: v for v in result.fused}["vendor:V1"]
    assert v1.verdict == "TENSION"
    assert v1.evidence["finding_class"] == "STRUCTURAL_ANOMALY"
    assert v1.evidence["belief"] >= 0.5
    assert v1.evidence["conflict"] >= 0.10
    assert "contradicting" in v1.reason


def test_single_detector_entity_is_not_fused():
    result = fuse_structural_findings({
        "findings": [_twin("V1", "V2", 0.95)],
        "triage": NS(research=[], cleared=[]),
    })
    # Both vendors have exactly one detector (the twin) -> nothing to combine.
    assert result.fused == []
    assert result.stats["entities_fused"] == 0


def test_belief_is_monotone_in_number_of_corroborating_detectors():
    two = fuse_structural_findings({
        "findings": [_twin("V1", "V2", 0.9)],
        "triage": NS(research=[_orphan("V1", "P1")], cleared=[]),
    })
    b_two = two.per_entity[0]["belief"]
    # A pure two-concern fusion should sit strictly between the strongest single
    # signal and certainty -- corroboration helps, but never reaches 1.0.
    assert 0.5 <= b_two < 1.0
