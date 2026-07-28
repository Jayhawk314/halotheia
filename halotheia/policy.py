# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""Conservative decision policy shared by all wiring experiments."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable

from .contracts import (
    Capability,
    ClaimEnvelope,
    DecisionState,
    EngineReceipt,
    ReceiptStatus,
    Stance,
)


@dataclass(frozen=True)
class PolicyResult:
    state: DecisionState
    reasons: tuple[str, ...]


class ConstitutionalPolicy:
    """Accept only receipted support; disagreement remains visible.

    A false/unknown result is not automatically a contradiction. Engines must
    explicitly emit ``CONTRADICT`` for rejection. Missing, degraded, skipped,
    failed, and experimental checks lead to quarantine.
    """

    def __init__(
        self,
        baseline: Iterable[Capability] = (
            Capability.GROUNDING,
            Capability.HONESTY,
            Capability.STRUCTURE,
        ),
        deep: Iterable[Capability] = (Capability.LOGIC, Capability.COHERENCE),
        deep_risk_threshold: float = 0.7,
    ) -> None:
        self.baseline = frozenset(baseline)
        self.deep = frozenset(deep)
        self.deep_risk_threshold = deep_risk_threshold

    def required_for(self, claim: ClaimEnvelope) -> frozenset[Capability]:
        required = set(self.baseline)
        required.update(claim.requested)
        if claim.risk >= self.deep_risk_threshold:
            required.update(self.deep)
        return frozenset(required)

    def decide(
        self,
        required: frozenset[Capability],
        receipts: Iterable[EngineReceipt],
    ) -> PolicyResult:
        receipts = tuple(receipts)
        contradictions = [
            receipt
            for receipt in receipts
            if receipt.status == ReceiptStatus.RAN and receipt.stance == Stance.CONTRADICT
        ]
        if contradictions:
            reasons = tuple(
                f"{receipt.engine} contradicted via {receipt.capability.value}: "
                f"{receipt.native_verdict}"
                for receipt in contradictions
            )
            return PolicyResult(DecisionState.REJECT, reasons)

        missing: list[str] = []
        for capability in sorted(required, key=lambda item: item.value):
            candidates = [r for r in receipts if r.capability == capability]
            if any(
                r.status == ReceiptStatus.RAN and r.stance == Stance.SUPPORT
                for r in candidates
            ):
                continue
            if not candidates:
                missing.append(f"no {capability.value} engine ran")
                continue
            states = ", ".join(
                f"{r.engine}:{r.status.value}/{r.stance.value}/{r.native_verdict}"
                for r in candidates
            )
            missing.append(f"{capability.value} unresolved ({states})")

        if missing:
            return PolicyResult(DecisionState.QUARANTINE, tuple(missing))
        return PolicyResult(DecisionState.ACCEPT, ("all required capabilities supplied receipted support",))

