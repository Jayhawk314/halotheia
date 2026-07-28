# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""Fresh domains wired into the same court, each in a few lines, all runnable.

These exist to prove the build recipe generalizes across the distinct
*verification shapes* (attribution, policy-rule-with-refusal, set-membership-
with-unknowns, safety-lookup-fail-closed, execution-standing). Every domain is a
gate or two over the same contracts, wirings, and ConstitutionalPolicy.

Run:  python -m examples.domain_demos
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from halotheia import Capability, ClaimEnvelope, WiringLab
from halotheia.contracts import EngineReceipt, GateRole, ReceiptStatus, Stance
from halotheia.honesty import HonestySession
from halotheia.policy import ConstitutionalPolicy
from halotheia.wirings import CouncilWiring


def _r(claim, engine, cap, stance, verdict, status=ReceiptStatus.RAN, witness=None):
    return EngineReceipt.create(
        claim=claim, engine=engine, capability=cap, role=GateRole.CHECKER,
        status=status, stance=stance, native_verdict=verdict,
        confidence=0.9 if stance == Stance.SUPPORT else 0.15, witness=witness,
        engine_version="demo/1")


def _norm(s: str) -> str:
    return " ".join(re.sub(r"[^a-z0-9' ]", " ", (s or "").lower()).split())


# --- Shape: attribution (RAG citation / quote provenance / contract clause) ---
class AttributionGate:
    """Does the cited source actually contain the passage the claim rests on?"""
    name = "attribution"; capabilities = frozenset({Capability.GROUNDING})
    role = GateRole.CHECKER; cost_tier = 1

    def evaluate(self, claim):
        src = claim.context.get("source_text")
        span = claim.context.get("span", "")
        if src is None:
            return [_r(claim, self.name, Capability.GROUNDING, Stance.UNRESOLVED,
                       "NO_SOURCE", ReceiptStatus.DEGRADED)]
        if _norm(span) in _norm(src):
            return [_r(claim, self.name, Capability.GROUNDING, Stance.SUPPORT, "ATTRIBUTED")]
        return [_r(claim, self.name, Capability.GROUNDING, Stance.CONTRADICT, "MISATTRIBUTED",
                   witness={"span": span[:60]})]


# --- Shape: policy-rule with honest refusal (KYC/AML, benefits eligibility) ---
class SanctionsGate:
    """Clear only if the sanctions list was actually consulted and had no hit."""
    name = "sanctions"; capabilities = frozenset({Capability.GROUNDING})
    role = GateRole.CHECKER; cost_tier = 0

    def __init__(self, sanctioned: set[str] | None):
        self.sanctioned = sanctioned  # None = list unavailable this run

    def evaluate(self, claim):
        subj = claim.subject
        if self.sanctioned is None:
            return [_r(claim, self.name, Capability.GROUNDING, Stance.UNRESOLVED,
                       "LIST_UNAVAILABLE", ReceiptStatus.DEGRADED)]
        if subj in self.sanctioned:
            return [_r(claim, self.name, Capability.GROUNDING, Stance.CONTRADICT, "SANCTIONED")]
        return [_r(claim, self.name, Capability.GROUNDING, Stance.SUPPORT, "CLEAR")]


class EligibilityRuleGate:
    """A deterministic rule over required fields; a missing field refuses, never guesses."""
    name = "eligibility_rule"; capabilities = frozenset({Capability.LOGIC})
    role = GateRole.CHECKER; cost_tier = 0

    def __init__(self, required_fields, threshold_field, threshold):
        self.fields = required_fields; self.tf = threshold_field; self.t = threshold

    def evaluate(self, claim):
        rec = claim.context.get("record", {})
        missing = [f for f in self.fields if f not in rec]
        if missing:
            return [_r(claim, self.name, Capability.LOGIC, Stance.UNRESOLVED, "MISSING_EVIDENCE",
                       ReceiptStatus.SKIPPED, witness={"missing": missing})]
        if rec.get(self.tf, 0) >= self.t:
            return [_r(claim, self.name, Capability.LOGIC, Stance.SUPPORT, "RULE_MET")]
        return [_r(claim, self.name, Capability.LOGIC, Stance.CONTRADICT, "RULE_FAILED")]


# --- Shape: set-membership with unknowns (SBOM / conflict minerals) ---
class BillOfMaterialsGate:
    """Unknown provenance quarantines; a disallowed license rejects; all-approved supports."""
    name = "bom_licenses"; capabilities = frozenset({Capability.STRUCTURE})
    role = GateRole.CHECKER; cost_tier = 1

    def __init__(self, licenses: dict[str, str], approved: set[str]):
        self.lic = licenses; self.approved = approved

    def evaluate(self, claim):
        comps = claim.context.get("components", [])
        unknown = [c for c in comps if c not in self.lic]
        disallowed = [c for c in comps if self.lic.get(c) not in self.approved and c not in unknown]
        if disallowed:
            return [_r(claim, self.name, Capability.STRUCTURE, Stance.CONTRADICT, "DISALLOWED_LICENSE",
                       witness={"disallowed": disallowed})]
        if unknown:
            return [_r(claim, self.name, Capability.STRUCTURE, Stance.UNRESOLVED, "UNKNOWN_PROVENANCE",
                       witness={"unknown": unknown})]
        return [_r(claim, self.name, Capability.STRUCTURE, Stance.SUPPORT, "ALL_APPROVED")]


# --- Shape: safety-lookup, fail-closed on the unknown (drug interaction) ---
class InteractionGate:
    """A prescription clears only if every drug is known AND no pair interacts."""
    name = "drug_interaction"; capabilities = frozenset({Capability.LOGIC})
    role = GateRole.CHECKER; cost_tier = 0

    def __init__(self, formulary: set[str], interactions: set[frozenset]):
        self.formulary = formulary; self.interactions = interactions

    def evaluate(self, claim):
        drugs = claim.context.get("drugs", [])
        unknown = [d for d in drugs if d not in self.formulary]
        if unknown:
            return [_r(claim, self.name, Capability.LOGIC, Stance.UNRESOLVED, "UNKNOWN_DRUG",
                       ReceiptStatus.DEGRADED, witness={"unknown": unknown})]
        for i in range(len(drugs)):
            for j in range(i + 1, len(drugs)):
                if frozenset({drugs[i], drugs[j]}) in self.interactions:
                    return [_r(claim, self.name, Capability.LOGIC, Stance.CONTRADICT,
                               "INTERACTION", witness={"pair": [drugs[i], drugs[j]]})]
        return [_r(claim, self.name, Capability.LOGIC, Stance.SUPPORT, "NO_INTERACTION")]


def _run(title, gates, caps, claims):
    lab = WiringLab(gates, policy=ConstitutionalPolicy(baseline=caps, deep=()))
    print(f"\n{title}")
    for label, ctx in claims:
        c = ClaimEnvelope.create(text=label, subject=ctx.pop("_subject", None), context=ctx)
        d = lab.evaluate(c, CouncilWiring()).decision
        print(f"  {label:<46} -> {d.state.value.upper()}")


def main():
    print("Fresh domains, one court:")

    _run("RAG citation / quote provenance / contract clause (attribution):",
         [AttributionGate()], (Capability.GROUNDING,), [
             ("quote is really in the cited opinion", {"span": "the statute is ambiguous",
                 "source_text": "We hold that the statute is ambiguous and remand."}),
             ("quote fabricated / misattributed", {"span": "the statute is crystal clear",
                 "source_text": "We hold that the statute is ambiguous and remand."}),
         ])

    _run("KYC / AML + benefits eligibility (policy-rule with honest refusal):",
         [SanctionsGate({"BadActor Ltd"}), EligibilityRuleGate({"income", "id_verified"}, "income", 30000)],
         (Capability.GROUNDING, Capability.LOGIC), [
             ("clean customer, income over threshold", {"_subject": "Acme Co",
                 "record": {"income": 50000, "id_verified": True}}),
             ("sanctioned customer", {"_subject": "BadActor Ltd",
                 "record": {"income": 90000, "id_verified": True}}),
             ("missing evidence -> honest refusal", {"_subject": "Sparse Co",
                 "record": {"income": 50000}}),  # id_verified absent
         ])

    _run("SBOM / dependency provenance (set-membership with unknowns):",
         [BillOfMaterialsGate({"libA": "MIT", "libB": "Apache-2.0", "libC": "GPL-3.0"}, {"MIT", "Apache-2.0"})],
         (Capability.STRUCTURE,), [
             ("all deps have approved licenses", {"components": ["libA", "libB"]}),
             ("a dep with an unknown license", {"components": ["libA", "libZ"]}),
             ("a dep with a disallowed license", {"components": ["libA", "libC"]}),
         ])

    _run("Drug interaction / contraindication (safety lookup, fail-closed):",
         [InteractionGate({"aspirin", "warfarin", "lisinopril"}, {frozenset({"aspirin", "warfarin"})})],
         (Capability.LOGIC,), [
             ("safe combination", {"drugs": ["lisinopril", "aspirin"]}),
             ("known dangerous interaction", {"drugs": ["aspirin", "warfarin"]}),
             ("unknown drug -> fail closed", {"drugs": ["aspirin", "mysterymed"]}),
         ])

    # CI/CD gate is literally the honesty core: a "tests pass" claim needs a run receipt.
    print("\nCI/CD verification gate (execution-standing, via the honesty core):")
    s = HonestySession()
    d1 = s.assess("the test suite passes", refers_to=["run://pytest"])
    print(f"  {'claims green with no run receipt':<46} -> {d1.state.value.upper()}")
    s.record_access("command", "run://pytest", content="14 passed")
    d2 = s.assess("the test suite passes", refers_to=["run://pytest"])
    print(f"  {'same claim after the run is recorded':<46} -> {d2.state.value.upper()}")


if __name__ == "__main__":
    main()
