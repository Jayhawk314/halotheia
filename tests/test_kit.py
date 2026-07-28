# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""The domain-verification kit: the factory and the shape skeletons."""

from __future__ import annotations

from halotheia.contracts import Capability, ClaimEnvelope, DecisionState
from halotheia.kit import (
    attribution_check,
    contradicts,
    court,
    custody_check,
    gate,
    membership_check,
    pairwise_safety_check,
    refuses,
    rule_check,
    supports,
    tally,
)
from halotheia.wirings import CouncilWiring


def decide(gates, required, **ctx):
    subject = ctx.pop("_subject", None)
    obj = ctx.pop("_obj", None)
    lab = court(gates, required=required)
    claim = ClaimEnvelope.create(text="t", subject=subject, obj=obj, context=ctx)
    return lab.evaluate(claim, CouncilWiring()).decision.state


G, L = (Capability.GROUNDING,), (Capability.LOGIC,)


def test_gate_factory_maps_verdicts_to_the_three_states():
    def check(claim):
        return {"good": supports("ok"), "bad": contradicts("nope"),
                "idk": refuses("dunno")}[claim.obj]
    g = [gate("demo", Capability.GROUNDING, check)]
    assert decide(g, G, _obj="good") == DecisionState.ACCEPT
    assert decide(g, G, _obj="bad") == DecisionState.REJECT
    assert decide(g, G, _obj="idk") == DecisionState.QUARANTINE


def test_membership_shape():
    g = [gate("m", Capability.GROUNDING, membership_check(
        approved=lambda x: x in {"a", "b"}, known=lambda x: x in {"a", "b", "c"}))]
    assert decide(g, G, items=["a", "b"]) == DecisionState.ACCEPT
    assert decide(g, G, items=["a", "z"]) == DecisionState.QUARANTINE   # unknown
    assert decide(g, G, items=["a", "c"]) == DecisionState.REJECT        # disallowed


def test_attribution_shape():
    g = [gate("attr", Capability.GROUNDING, attribution_check())]
    src = "we hold the statute is ambiguous"
    assert decide(g, G, span="statute is ambiguous", source_text=src) == DecisionState.ACCEPT
    assert decide(g, G, span="statute is clear", source_text=src) == DecisionState.REJECT
    assert decide(g, G, span="x", source_text=None) == DecisionState.QUARANTINE  # fail closed


def test_rule_shape_refuses_on_missing_field():
    g = [gate("rule", Capability.LOGIC, rule_check(
        required_fields=("income",), rule=lambda r: r["income"] >= 100))]
    assert decide(g, L, record={"income": 200}) == DecisionState.ACCEPT
    assert decide(g, L, record={"income": 50}) == DecisionState.REJECT
    assert decide(g, L, record={}) == DecisionState.QUARANTINE           # missing evidence


def test_custody_shape():
    g = [gate("cust", Capability.GROUNDING, custody_check(signed={("a", "b"), ("b", "c")}))]
    assert decide(g, G, hops=["a", "b", "c"]) == DecisionState.ACCEPT
    assert decide(g, G, hops=["a", "c"]) == DecisionState.REJECT          # broken link


def test_pairwise_safety_fails_closed_on_unknown():
    g = [gate("safe", Capability.LOGIC, pairwise_safety_check(
        known=lambda d: d in {"x", "y"}, forbidden=lambda a, b: {a, b} == {"x", "y"}))]
    assert decide(g, L, items=["x"]) == DecisionState.ACCEPT
    assert decide(g, L, items=["x", "y"]) == DecisionState.REJECT         # forbidden pair
    assert decide(g, L, items=["x", "q"]) == DecisionState.QUARANTINE     # unknown item


def test_tally_reports_all_four_wirings():
    g = [gate("m", Capability.GROUNDING, membership_check(
        approved=lambda x: True, known=lambda x: True))]
    lab = court(g, required=G)
    claim = ClaimEnvelope.create(text="t", context={"items": ["a"]})
    result = tally(lab, [claim])
    assert set(result) == {"sequential", "council", "adaptive", "adversarial"}
    assert all(v == {"accept": 1} for v in result.values())
