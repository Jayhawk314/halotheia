# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

from __future__ import annotations

import pytest

from halotheia import (
    AdaptiveWiring,
    Capability,
    ClaimEnvelope,
    CouncilWiring,
    DecisionState,
    SequentialWiring,
    WiringLab,
)
from halotheia.audit import InMemoryAuditSink
from halotheia.contracts import GateRole, ReceiptStatus, Stance
from halotheia.gates import CallableGate, EvidenceGroundingGate, ExperimentalGate, GateObservation


def evidence_claim(**overrides):
    from halotheia import EvidenceRef

    values = {
        "text": "A relates_to C",
        "subject": "A",
        "relation": "relates_to",
        "obj": "C",
        "risk": 0.2,
        "evidence": (EvidenceRef.from_content("file", "graph.json", "A -> B -> C"),),
    }
    values.update(overrides)
    return ClaimEnvelope.create(**values)


def gate(name, capability, stance=Stance.SUPPORT, *, status=ReceiptStatus.RAN, tier=1):
    return CallableGate(
        name,
        capability,
        lambda claim: GateObservation(stance, name.upper(), 0.9, status=status),
        cost_tier=tier,
    )


def base_gates():
    return [
        EvidenceGroundingGate(),
        gate("honesty", Capability.HONESTY),
        gate("structure", Capability.STRUCTURE),
    ]


def test_accept_requires_all_baseline_receipts():
    decision = WiringLab(base_gates()).evaluate(evidence_claim(), CouncilWiring()).decision
    assert decision.state == DecisionState.ACCEPT
    assert decision.complete_receipt_fraction == 1.0


def test_missing_gate_quarantines_instead_of_silent_fallback():
    decision = WiringLab(base_gates()[:-1]).evaluate(evidence_claim(), CouncilWiring()).decision
    assert decision.state == DecisionState.QUARANTINE
    assert "no structure engine ran" in decision.reasons


def test_explicit_contradiction_rejects():
    gates = base_gates() + [gate("counterexample", Capability.COHERENCE, Stance.CONTRADICT)]
    claim = evidence_claim(requested=frozenset({Capability.COHERENCE}))
    decision = WiringLab(gates).evaluate(claim, CouncilWiring()).decision
    assert decision.state == DecisionState.REJECT
    assert "counterexample contradicted" in decision.reasons[0]


@pytest.mark.parametrize("status", [ReceiptStatus.DEGRADED, ReceiptStatus.ERROR, ReceiptStatus.SKIPPED])
def test_non_ran_support_cannot_satisfy_policy(status):
    gates = [EvidenceGroundingGate(), gate("honesty", Capability.HONESTY), gate("structure", Capability.STRUCTURE, status=status)]
    decision = WiringLab(gates).evaluate(evidence_claim(), CouncilWiring()).decision
    assert decision.state == DecisionState.QUARANTINE


def test_experimental_higher_order_result_cannot_pass_as_evidence():
    experimental = ExperimentalGate(
        "higher_order_optimus_l3",
        Capability.STRUCTURE,
        lambda claim: GateObservation(Stance.SUPPORT, "FACTORIZATION", 0.5),
    )
    gates = [EvidenceGroundingGate(), gate("honesty", Capability.HONESTY), experimental]
    decision = WiringLab(gates).evaluate(evidence_claim(), CouncilWiring()).decision
    assert decision.state == DecisionState.QUARANTINE
    assert "experimental/support" in decision.reasons[0]


def test_hash_mismatch_is_a_real_contradiction():
    from halotheia import EvidenceRef

    bad = EvidenceRef("file", "graph.json", "tampered", "sha256:not-the-content")
    decision = WiringLab(base_gates()).evaluate(evidence_claim(evidence=(bad,)), CouncilWiring()).decision
    assert decision.state == DecisionState.REJECT


def test_sequential_short_circuits_but_council_preserves_all_views():
    gates = [
        EvidenceGroundingGate(),
        gate("early_counterexample", Capability.HONESTY, Stance.CONTRADICT, tier=1),
        gate("expensive_structure", Capability.STRUCTURE, tier=4),
    ]
    claim = evidence_claim()
    lab = WiringLab(gates)
    sequential = lab.evaluate(claim, SequentialWiring())
    council = lab.evaluate(claim, CouncilWiring())
    assert len(sequential.decision.receipts) == 2
    assert len(council.decision.receipts) == 3
    assert sequential.decision.state == council.decision.state == DecisionState.REJECT


def test_adaptive_stops_when_capability_cover_is_complete():
    gates = base_gates() + [gate("unused_deep", Capability.LOGIC, tier=4)]
    evaluation = WiringLab(gates).evaluate(evidence_claim(), AdaptiveWiring())
    assert evaluation.decision.state == DecisionState.ACCEPT
    assert all(receipt.engine != "unused_deep" for receipt in evaluation.decision.receipts)


def test_high_risk_claim_escalates_to_logic_and_coherence():
    claim = evidence_claim(risk=0.9)
    decision = WiringLab(base_gates()).evaluate(claim, AdaptiveWiring()).decision
    assert decision.state == DecisionState.QUARANTINE
    assert Capability.LOGIC in decision.required
    assert Capability.COHERENCE in decision.required


def test_audit_receives_every_decision():
    audit = InMemoryAuditSink()
    lab = WiringLab(base_gates(), audit=audit)
    decision = lab.evaluate(evidence_claim(), CouncilWiring()).decision
    assert audit.decisions == [decision]

