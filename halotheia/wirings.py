# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""Alternative ways to arrange the same gates.

These classes are intentionally small. They are experimental policies, not
ontologies: changing the wiring must never change what a receipt means.
"""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Iterable, Protocol, Sequence

from .contracts import (
    Capability,
    ClaimEnvelope,
    EngineReceipt,
    GateRole,
    ReceiptStatus,
    Stance,
)


class Gate(Protocol):
    name: str
    capabilities: frozenset[Capability]
    role: GateRole
    cost_tier: int

    def evaluate(self, claim: ClaimEnvelope) -> Sequence[EngineReceipt]: ...


@dataclass(frozen=True)
class WiringRun:
    name: str
    receipts: tuple[EngineReceipt, ...]
    trace: tuple[str, ...]
    duration_ms: float


class Wiring(Protocol):
    name: str

    def run(
        self,
        claim: ClaimEnvelope,
        gates: Sequence[Gate],
        required: frozenset[Capability],
    ) -> WiringRun: ...


def _error_receipts(gate: Gate, claim: ClaimEnvelope, exc: Exception) -> list[EngineReceipt]:
    capabilities = gate.capabilities or frozenset({Capability.AUDIT})
    return [
        EngineReceipt.create(
            claim=claim,
            engine=gate.name,
            capability=capability,
            role=gate.role,
            status=ReceiptStatus.ERROR,
            stance=Stance.UNRESOLVED,
            native_verdict=type(exc).__name__,
            detail=str(exc),
        )
        for capability in capabilities
    ]


def _invoke(gate: Gate, claim: ClaimEnvelope) -> tuple[list[EngineReceipt], str]:
    try:
        receipts = list(gate.evaluate(claim))
        return receipts, f"{gate.name}: {len(receipts)} receipt(s)"
    except Exception as exc:  # the failure becomes data; it never vanishes
        return _error_receipts(gate, claim, exc), f"{gate.name}: ERROR {type(exc).__name__}"


def _has_contradiction(receipts: Iterable[EngineReceipt]) -> bool:
    return any(r.status == ReceiptStatus.RAN and r.stance == Stance.CONTRADICT for r in receipts)


def _supported(receipts: Iterable[EngineReceipt]) -> set[Capability]:
    return {
        r.capability
        for r in receipts
        if r.status == ReceiptStatus.RAN and r.stance == Stance.SUPPORT
    }


class CouncilWiring:
    """Run every relevant court and preserve the full disagreement surface."""

    name = "council"

    def run(self, claim: ClaimEnvelope, gates: Sequence[Gate], required: frozenset[Capability]) -> WiringRun:
        started = time.perf_counter()
        receipts: list[EngineReceipt] = []
        trace: list[str] = []
        for gate in gates:
            produced, step = _invoke(gate, claim)
            receipts.extend(produced)
            trace.append(step)
        return WiringRun(self.name, tuple(receipts), tuple(trace), (time.perf_counter() - started) * 1000)


class SequentialWiring:
    """A cheap pipeline that stops at the first explicit contradiction."""

    name = "sequential"

    def run(self, claim: ClaimEnvelope, gates: Sequence[Gate], required: frozenset[Capability]) -> WiringRun:
        started = time.perf_counter()
        receipts: list[EngineReceipt] = []
        trace: list[str] = []
        for gate in sorted(gates, key=lambda item: item.cost_tier):
            produced, step = _invoke(gate, claim)
            receipts.extend(produced)
            trace.append(step)
            if _has_contradiction(produced):
                trace.append("short-circuit: explicit contradiction")
                break
        return WiringRun(self.name, tuple(receipts), tuple(trace), (time.perf_counter() - started) * 1000)


class AdaptiveWiring:
    """Run cheap checks first; buy deeper reasoning only while evidence is missing."""

    name = "adaptive"

    def run(self, claim: ClaimEnvelope, gates: Sequence[Gate], required: frozenset[Capability]) -> WiringRun:
        started = time.perf_counter()
        receipts: list[EngineReceipt] = []
        trace: list[str] = []
        tiers = sorted({gate.cost_tier for gate in gates})
        for tier in tiers:
            tier_gates = [gate for gate in gates if gate.cost_tier == tier]
            for gate in tier_gates:
                produced, step = _invoke(gate, claim)
                receipts.extend(produced)
                trace.append(f"tier {tier} / {step}")
            if _has_contradiction(receipts):
                trace.append("stop: explicit contradiction")
                break
            if required <= _supported(receipts):
                trace.append("stop: required capability cover complete")
                break
            trace.append(f"escalate: missing {sorted(c.value for c in required - _supported(receipts))}")
        return WiringRun(self.name, tuple(receipts), tuple(trace), (time.perf_counter() - started) * 1000)


class AdversarialWiring:
    """Run advocate and skeptic first, then arbiters/checkers.

    This wiring is useful for falsification experiments. Advocate output never
    gains special authority; the common constitutional policy still decides.
    """

    name = "adversarial"

    def run(self, claim: ClaimEnvelope, gates: Sequence[Gate], required: frozenset[Capability]) -> WiringRun:
        started = time.perf_counter()
        receipts: list[EngineReceipt] = []
        trace: list[str] = []
        order = (GateRole.ADVOCATE, GateRole.SKEPTIC, GateRole.ARBITER, GateRole.CHECKER)
        for role in order:
            for gate in sorted((g for g in gates if g.role == role), key=lambda item: item.cost_tier):
                produced, step = _invoke(gate, claim)
                receipts.extend(produced)
                trace.append(f"{role.value} / {step}")
        return WiringRun(self.name, tuple(receipts), tuple(trace), (time.perf_counter() - started) * 1000)

