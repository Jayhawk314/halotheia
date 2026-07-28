# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""The domain-verification kit — stand up a new domain in a few lines.

Every domain in this system is the same shape: wrap a deterministic check as a
gate, feed it to the court, read accept/quarantine/reject. This module removes
the boilerplate so a domain author writes only the check.

    from halotheia.kit import gate, supports, contradicts, refuses, court, tally
    from halotheia.contracts import Capability, ClaimEnvelope

    def in_catalog(claim):
        return supports("listed") if claim.obj in CATALOG else contradicts("not_listed")

    lab = court([gate("catalog", Capability.GROUNDING, in_catalog)],
                required=(Capability.GROUNDING,))
    lab.evaluate(ClaimEnvelope.create(text="SKU-9 is a real product", obj="SKU-9"),
                 CouncilWiring()).decision.state   # -> DecisionState.ACCEPT

The seven verification shapes from the Build Playbook are provided as
check-factories below; each is a few lines you parameterise with your own data.
"""

from __future__ import annotations

import re
import time
from collections import Counter
from dataclasses import dataclass
from typing import Any, Callable, Sequence

from .contracts import (
    Capability,
    ClaimEnvelope,
    EngineReceipt,
    GateRole,
    ReceiptStatus,
    Stance,
)
from .lab import WiringLab
from .policy import ConstitutionalPolicy
from .wirings import AdaptiveWiring, AdversarialWiring, CouncilWiring, SequentialWiring

ALL_WIRINGS = (SequentialWiring(), CouncilWiring(), AdaptiveWiring(), AdversarialWiring())


# --- the verdict a check returns -------------------------------------------------

@dataclass(frozen=True)
class Verdict:
    """What a check says about one claim. Use the constructors below."""
    stance: Stance
    verdict: str
    confidence: float = 0.0
    witness: Any = None
    status: ReceiptStatus = ReceiptStatus.RAN


def supports(verdict: str, *, confidence: float = 0.9, witness: Any = None) -> Verdict:
    return Verdict(Stance.SUPPORT, verdict, confidence, witness)


def contradicts(verdict: str, *, confidence: float = 0.9, witness: Any = None) -> Verdict:
    """An affirmative violation → REJECT. Use only when the check *proved* it wrong."""
    return Verdict(Stance.CONTRADICT, verdict, confidence, witness)


def unresolved(verdict: str, *, witness: Any = None, degraded: bool = False) -> Verdict:
    return Verdict(Stance.UNRESOLVED, verdict, 0.0, witness,
                   ReceiptStatus.DEGRADED if degraded else ReceiptStatus.RAN)


def refuses(verdict: str = "cannot_check", *, witness: Any = None) -> Verdict:
    """The check could not run (missing/unknown evidence) → fail closed to QUARANTINE."""
    return Verdict(Stance.UNRESOLVED, verdict, 0.0, witness, ReceiptStatus.SKIPPED)


Check = Callable[[ClaimEnvelope], "Verdict | Sequence[Verdict]"]


# --- the gate factory: a check function becomes a Gate --------------------------

class _CheckGate:
    def __init__(self, name, capability, check, cost_tier, role, engine_version):
        self.name = name
        self.capabilities = frozenset({capability})
        self._capability = capability
        self.cost_tier = cost_tier
        self.role = role
        self._check = check
        self.engine_version = engine_version

    def evaluate(self, claim: ClaimEnvelope) -> Sequence[EngineReceipt]:
        started = time.perf_counter()
        result = self._check(claim)
        verdicts = list(result) if isinstance(result, (list, tuple)) else [result]
        duration = (time.perf_counter() - started) * 1000
        return [
            EngineReceipt.create(
                claim=claim, engine=self.name, engine_version=self.engine_version,
                capability=self._capability, role=self.role, status=v.status,
                stance=v.stance, native_verdict=v.verdict, confidence=v.confidence,
                witness=v.witness, duration_ms=duration)
            for v in verdicts
        ]


def gate(name: str, capability: Capability, check: Check, *,
         cost_tier: int = 1, role: GateRole = GateRole.CHECKER,
         engine_version: str = "kit") -> _CheckGate:
    """Wrap a ``check(claim) -> Verdict`` as a gate. That is the whole adapter."""
    return _CheckGate(name, capability, check, cost_tier, role, engine_version)


# --- the harness ----------------------------------------------------------------

def court(gates: Sequence[Any], *, required: Sequence[Capability],
          policy: ConstitutionalPolicy | None = None) -> WiringLab:
    """A ready lab: the gates under a policy requiring exactly ``required``."""
    return WiringLab(list(gates),
                     policy=policy or ConstitutionalPolicy(baseline=tuple(required), deep=()))


def tally(lab: WiringLab, claims: Sequence[ClaimEnvelope],
          wirings: Sequence[Any] = ALL_WIRINGS) -> dict[str, dict[str, int]]:
    """Per-wiring accept/quarantine/reject counts over the claims."""
    out: dict[str, dict[str, int]] = {}
    for wiring in wirings:
        counts: Counter[str] = Counter()
        for claim in claims:
            counts[lab.evaluate(claim, wiring).decision.state.value] += 1
        out[wiring.name] = dict(counts)
    return out


# --- the seven shapes, as check-factories --------------------------------------

def _norm(s: str) -> str:
    return " ".join(re.sub(r"[^a-z0-9' ]", " ", (s or "").lower()).split())


def membership_check(*, items_key: str = "items", approved: Callable[[Any], bool],
                     known: Callable[[Any], bool]) -> Check:
    """Shape 3 — set membership with unknowns. Unknown → quarantine; disallowed → reject."""
    def check(claim):
        items = claim.context.get(items_key, [])
        unknown = [i for i in items if not known(i)]
        disallowed = [i for i in items if known(i) and not approved(i)]
        if disallowed:
            return contradicts("disallowed", witness={"disallowed": disallowed})
        if unknown:
            return unresolved("unknown", witness={"unknown": unknown})
        return supports("all_approved")
    return check


def attribution_check(*, span_key: str = "span", source_key: str = "source_text") -> Check:
    """Shape 2 — does the cited source actually contain the passage?"""
    def check(claim):
        source = claim.context.get(source_key)
        span = claim.context.get(span_key, "")
        if source is None:
            return refuses("no_source")
        if _norm(span) in _norm(source):
            return supports("attributed")
        return contradicts("misattributed", witness={"span": span[:80]})
    return check


def rule_check(*, record_key: str = "record", required_fields: Sequence[str],
               rule: Callable[[dict], bool]) -> Check:
    """Shape 5 — policy rule with honest refusal. A missing field refuses, never guesses."""
    def check(claim):
        record = claim.context.get(record_key, {})
        missing = [f for f in required_fields if f not in record]
        if missing:
            return refuses("missing_evidence", witness={"missing": missing})
        return supports("rule_met") if rule(record) else contradicts("rule_failed")
    return check


def custody_check(*, hops_key: str = "hops", signed: set) -> Check:
    """Shape 6 — chain of custody. A broken/unsigned link is a contradiction."""
    def check(claim):
        hops = claim.context.get(hops_key, [])
        broken = [f"{a}->{b}" for a, b in zip(hops, hops[1:]) if (a, b) not in signed]
        if broken:
            return contradicts("broken_link", witness={"broken": broken})
        return supports("custody_intact")
    return check


def pairwise_safety_check(*, items_key: str = "items", known: Callable[[Any], bool],
                          forbidden: Callable[[Any, Any], bool]) -> Check:
    """Shape 5 variant — safety lookup, fail closed. Unknown item quarantines; a
    forbidden pair rejects."""
    def check(claim):
        items = claim.context.get(items_key, [])
        unknown = [i for i in items if not known(i)]
        if unknown:
            return unresolved("unknown_item", witness={"unknown": unknown}, degraded=True)
        for i in range(len(items)):
            for j in range(i + 1, len(items)):
                if forbidden(items[i], items[j]):
                    return contradicts("forbidden_pair", witness={"pair": [items[i], items[j]]})
        return supports("safe")
    return check
