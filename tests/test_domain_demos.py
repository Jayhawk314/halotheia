# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""Lock in the fresh-domain demos: one assertion per verification shape."""

from __future__ import annotations

from halotheia import Capability, ClaimEnvelope, WiringLab
from halotheia.contracts import DecisionState
from halotheia.policy import ConstitutionalPolicy
from halotheia.wirings import CouncilWiring
from examples.domain_demos import (
    AttributionGate,
    BillOfMaterialsGate,
    EligibilityRuleGate,
    InteractionGate,
    SanctionsGate,
)


def decide(gates, caps, **ctx):
    subject = ctx.pop("_subject", None)
    lab = WiringLab(gates, policy=ConstitutionalPolicy(baseline=caps, deep=()))
    claim = ClaimEnvelope.create(text="demo", subject=subject, context=ctx)
    return lab.evaluate(claim, CouncilWiring()).decision.state


G = (Capability.GROUNDING,)
L = (Capability.LOGIC,)
S = (Capability.STRUCTURE,)


def test_attribution_accepts_real_quote_and_rejects_fabrication():
    src = "We hold that the statute is ambiguous."
    assert decide([AttributionGate()], G, span="statute is ambiguous", source_text=src) == DecisionState.ACCEPT
    assert decide([AttributionGate()], G, span="statute is clear", source_text=src) == DecisionState.REJECT


def test_attribution_without_source_fails_closed():
    assert decide([AttributionGate()], G, span="anything", source_text=None) == DecisionState.QUARANTINE


def test_policy_rule_accepts_rejects_and_refuses_on_missing_evidence():
    gates = [SanctionsGate({"BadActor"}), EligibilityRuleGate({"income", "id_verified"}, "income", 30000)]
    caps = (Capability.GROUNDING, Capability.LOGIC)
    assert decide(gates, caps, _subject="Acme", record={"income": 50000, "id_verified": True}) == DecisionState.ACCEPT
    assert decide(gates, caps, _subject="BadActor", record={"income": 90000, "id_verified": True}) == DecisionState.REJECT
    assert decide(gates, caps, _subject="Sparse", record={"income": 50000}) == DecisionState.QUARANTINE  # missing field


def test_sanctions_list_unavailable_fails_closed():
    assert decide([SanctionsGate(None)], G, _subject="Anyone") == DecisionState.QUARANTINE


def test_bom_distinguishes_unknown_from_disallowed():
    lic = {"libA": "MIT", "libC": "GPL-3.0"}
    gate = [BillOfMaterialsGate(lic, {"MIT"})]
    assert decide(gate, S, components=["libA"]) == DecisionState.ACCEPT
    assert decide(gate, S, components=["libA", "libZ"]) == DecisionState.QUARANTINE   # unknown provenance
    assert decide(gate, S, components=["libA", "libC"]) == DecisionState.REJECT        # disallowed license


def test_interaction_fails_closed_on_unknown_drug():
    gate = [InteractionGate({"aspirin", "warfarin"}, {frozenset({"aspirin", "warfarin"})})]
    assert decide(gate, L, drugs=["aspirin"]) == DecisionState.ACCEPT
    assert decide(gate, L, drugs=["aspirin", "warfarin"]) == DecisionState.REJECT
    assert decide(gate, L, drugs=["aspirin", "mysterymed"]) == DecisionState.QUARANTINE  # unknown -> fail closed
