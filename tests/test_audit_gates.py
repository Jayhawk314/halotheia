# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""No-network, no-noesi tests for the audit gate adapter and stance mapping."""

from __future__ import annotations

from halotheia import Capability, ClaimEnvelope, WiringLab
from halotheia.audit_gates import SeamVerdictGate, map_seam_verdict
from halotheia.contracts import DecisionState, ReceiptStatus, Stance
from halotheia.policy import ConstitutionalPolicy
from halotheia.wirings import AdaptiveWiring, CouncilWiring


def seam(verdict: str, *, key=("revenue_ar", "AR-1"), kind="exception",
         finding_class=None, policy="audit.revenue_ar") -> dict:
    ev = {"kind": kind}
    if finding_class is not None:
        ev["finding_class"] = finding_class
    return {
        "verdict": verdict, "policy": policy, "sources": ["recorded", "audit_evidence"],
        "score": 101.1, "reason": f"{verdict} on {key}", "evidence": ev,
        "receipt_id": "deadbeef",
    }


def claim(key=("revenue_ar", "AR-1")) -> ClaimEnvelope:
    return ClaimEnvelope.create(
        text=f"finding {key} is a reportable exception",
        subject=str(key), relation="is", obj="reportable_exception",
        context={"key": list(key)},
    )


# An exception claim is ACCEPT-eligible only on a proved recompute contradiction.
POLICY = ConstitutionalPolicy(baseline=(Capability.LOGIC,), deep=())


def test_clash_supports_the_exception_and_accepts():
    stance, status, verdict, _ = map_seam_verdict(seam("CLASH"))
    assert (stance, status, verdict) == (Stance.SUPPORT, ReceiptStatus.RAN, "proved_exception")
    gate = SeamVerdictGate("recompute", Capability.LOGIC, 1, lambda key: [seam("CLASH")])
    lab = WiringLab([gate], policy=POLICY)
    decision = lab.evaluate(claim(), CouncilWiring()).decision
    assert decision.state == DecisionState.ACCEPT
    assert decision.receipts[0].witness["receipt_id"] == "deadbeef"


def test_agree_contradicts_the_exception_and_dismisses():
    stance, _, verdict, _ = map_seam_verdict(seam("AGREE"))
    assert (stance, verdict) == (Stance.CONTRADICT, "reconciles")
    gate = SeamVerdictGate("recompute", Capability.LOGIC, 1, lambda key: [seam("AGREE")])
    decision = WiringLab([gate], policy=POLICY).evaluate(claim(), CouncilWiring()).decision
    assert decision.state == DecisionState.REJECT


def test_risk_tension_only_quarantines():
    """A risk signal is a reason to look, never a reported finding — and its
    native verdict stays visible on the receipt."""
    gate = SeamVerdictGate("apollo_recompute", Capability.LOGIC, 1,
                           lambda key: [seam("TENSION", kind="risk")])
    decision = WiringLab([gate], policy=POLICY).evaluate(claim(), CouncilWiring()).decision
    assert decision.state == DecisionState.QUARANTINE
    assert decision.receipts[0].native_verdict == "tension"
    assert decision.receipts[0].stance == Stance.UNRESOLVED


def test_refusal_overrides_the_verdict_name_to_scope_limitation():
    stance, status, verdict, _ = map_seam_verdict(seam("CLASH", finding_class="REFUSAL"))
    assert (stance, status, verdict) == (Stance.UNRESOLVED, ReceiptStatus.SKIPPED, "scope_limitation")


def test_kind_filter_routes_one_engine_to_capability_typed_gates():
    mixed = [seam("CLASH", kind="exception"), seam("TENSION", kind="risk")]
    recompute = SeamVerdictGate("recompute", Capability.LOGIC, 1, lambda key: mixed, kinds={"exception"})
    receipts = list(recompute.evaluate(claim()))
    assert len(receipts) == 1
    assert receipts[0].native_verdict == "proved_exception"


def test_adaptive_escalates_by_cost_tier_across_required_engines():
    """Structural-path pattern: cheap referential first, escalate to the
    expensive structural engine until the required cover is complete."""
    calls = []
    referential = SeamVerdictGate("referential", Capability.GROUNDING, 0,
                                  lambda key: calls.append("referential") or [seam("CLASH")])
    structural = SeamVerdictGate("structural", Capability.STRUCTURE, 1,
                                 lambda key: calls.append("structural") or [seam("CLASH")])
    policy = ConstitutionalPolicy(baseline=(Capability.GROUNDING, Capability.STRUCTURE), deep=())
    decision = WiringLab([referential, structural], policy=policy).evaluate(claim(), AdaptiveWiring()).decision
    assert decision.state == DecisionState.ACCEPT
    assert calls == ["referential", "structural"]  # tier 0 before tier 1


def test_multiple_findings_same_key_all_receipted():
    gate = SeamVerdictGate("recompute", Capability.LOGIC, 1,
                           lambda key: [seam("CLASH"), seam("CLASH")])
    receipts = list(gate.evaluate(claim()))
    assert len(receipts) == 2
    assert all(r.stance == Stance.SUPPORT for r in receipts)
