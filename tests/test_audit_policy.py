# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

from __future__ import annotations

from halotheia import Capability, ClaimEnvelope, CouncilWiring, DecisionState, WiringLab
from halotheia.audit_entities import EntityClearanceGate, map_clearance_verdict, refusal_finding
from halotheia.audit_policy import AuditDisagreementPolicy, audit_bucket
from halotheia.contracts import ReceiptStatus, Stance


def finding(verdict: str, *, reason: str = "test", finding_class: str | None = None):
    evidence = {"entity": "vendor:1"}
    if finding_class:
        evidence["finding_class"] = finding_class
    return {
        "key": ("entity", "vendor:1"),
        "verdict": verdict,
        "policy": "test",
        "sources": ("fixture",),
        "score": 1.0,
        "reason": reason,
        "evidence": evidence,
        "receipt_id": f"receipt-{verdict}",
    }


def claim(*capabilities):
    return ClaimEnvelope.create(
        text="vendor:1 clears AP screening",
        context={"entity": "vendor:1"},
        requested=frozenset(capabilities),
    )


def policy():
    return AuditDisagreementPolicy(baseline=(), deep=())


def test_support_plus_contradiction_is_disagreement_quarantine():
    referential = EntityClearanceGate(
        "referential", Capability.GROUNDING, 0, lambda entity: [finding("AGREE")]
    )
    structural = EntityClearanceGate(
        "structural", Capability.STRUCTURE, 1, lambda entity: [finding("ORPHAN")]
    )
    decision = WiringLab([referential, structural], policy=policy()).evaluate(
        claim(Capability.GROUNDING, Capability.STRUCTURE), CouncilWiring()
    ).decision
    assert decision.state == DecisionState.QUARANTINE
    assert audit_bucket(decision.state, decision.reasons) == "disagreement"
    assert {r.stance for r in decision.receipts} == {Stance.SUPPORT, Stance.CONTRADICT}
    assert len(decision.receipts) == 2


def test_contradiction_without_support_is_exception():
    structural = EntityClearanceGate(
        "structural", Capability.STRUCTURE, 1, lambda entity: [finding("CLASH")]
    )
    decision = WiringLab([structural], policy=policy()).evaluate(
        claim(Capability.STRUCTURE), CouncilWiring()
    ).decision
    assert decision.state == DecisionState.REJECT
    assert audit_bucket(decision.state, decision.reasons) == "exception"


def test_clean_support_accepts_and_clears():
    structural = EntityClearanceGate(
        "structural", Capability.STRUCTURE, 1, lambda entity: [finding("AGREE")]
    )
    decision = WiringLab([structural], policy=policy()).evaluate(
        claim(Capability.STRUCTURE), CouncilWiring()
    ).decision
    assert decision.state == DecisionState.ACCEPT
    assert audit_bucket(decision.state, decision.reasons) == "cleared"


def test_refusal_is_first_class_research_quarantine():
    refused = refusal_finding({"procedure": "bank_clearing", "reason": "no bank feed"})
    gate = EntityClearanceGate(
        "scope", Capability.HONESTY, 0, lambda entity: [refused]
    )
    decision = WiringLab([gate], policy=policy()).evaluate(
        claim(Capability.HONESTY), CouncilWiring()
    ).decision
    assert decision.state == DecisionState.QUARANTINE
    assert decision.receipts[0].status == ReceiptStatus.SKIPPED
    assert decision.receipts[0].native_verdict == "scope_limitation"
    assert audit_bucket(decision.state, decision.reasons) == "research"


def test_ambiguous_fusion_is_research_not_exception():
    fusion = EntityClearanceGate(
        "fusion", Capability.COHERENCE, 2, lambda entity: [finding("AMBIGUOUS")]
    )
    decision = WiringLab([fusion], policy=policy()).evaluate(
        claim(Capability.COHERENCE), CouncilWiring()
    ).decision
    assert decision.state == DecisionState.QUARANTINE
    assert decision.receipts[0].native_verdict == "fusion_ambiguous"
    assert audit_bucket(decision.state, decision.reasons) == "research"


def test_clearance_mapping_does_not_promote_tension():
    stance, status, native, _ = map_clearance_verdict(finding("TENSION"))
    assert (stance, status, native) == (Stance.UNRESOLVED, ReceiptStatus.RAN, "tension")

