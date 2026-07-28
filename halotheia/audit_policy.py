# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""Audit-specific adjudication where disagreement is a review state, not a loss.

The base constitutional policy is intentionally strict: any explicit
contradiction rejects.  Audit screening needs one additional distinction.  A
clearance claim can have real support from one procedure and a real
contradiction from another procedure at the same entity.  Neither receipt should
erase the other, so the item is quarantined as ``engine_disagreement``.
"""

from __future__ import annotations

from typing import Iterable

from .contracts import Capability, DecisionState, EngineReceipt, ReceiptStatus, Stance
from .policy import ConstitutionalPolicy, PolicyResult


class AuditDisagreementPolicy(ConstitutionalPolicy):
    """Preserve cross-engine disagreement and scope limitations for review."""

    def decide(
        self,
        required: frozenset[Capability],
        receipts: Iterable[EngineReceipt],
    ) -> PolicyResult:
        receipts = tuple(receipts)
        support = [
            receipt for receipt in receipts
            if receipt.status == ReceiptStatus.RAN and receipt.stance == Stance.SUPPORT
        ]
        contradictions = [
            receipt for receipt in receipts
            if receipt.status == ReceiptStatus.RAN and receipt.stance == Stance.CONTRADICT
        ]

        if support and contradictions:
            supporters = ", ".join(
                f"{r.engine}/{r.capability.value}:{r.native_verdict}" for r in support
            )
            challengers = ", ".join(
                f"{r.engine}/{r.capability.value}:{r.native_verdict}"
                for r in contradictions
            )
            return PolicyResult(
                DecisionState.QUARANTINE,
                (
                    "engine_disagreement: receipted support and contradiction coexist",
                    f"support=[{supporters}]",
                    f"contradiction=[{challengers}]",
                ),
            )

        refusals = [
            receipt for receipt in receipts
            if receipt.native_verdict == "scope_limitation"
            or receipt.status == ReceiptStatus.SKIPPED
        ]
        if refusals:
            return PolicyResult(
                DecisionState.QUARANTINE,
                tuple(
                    f"scope_limitation: {r.engine}/{r.capability.value}: {r.detail or r.native_verdict}"
                    for r in refusals
                ),
            )

        ambiguous = [
            receipt for receipt in receipts
            if receipt.native_verdict in {"ambiguous", "fusion_ambiguous"}
        ]
        if ambiguous:
            return PolicyResult(
                DecisionState.QUARANTINE,
                tuple(
                    f"fusion_ambiguous: {r.engine}: {r.detail or r.native_verdict}"
                    for r in ambiguous
                ),
            )

        return super().decide(required, receipts)


def audit_bucket(state: DecisionState, reasons: Iterable[str]) -> str:
    """Map a clearance decision into the four workpaper scoreboard buckets."""
    reasons = tuple(reasons)
    if any(reason.startswith("engine_disagreement:") for reason in reasons):
        return "disagreement"
    if state == DecisionState.ACCEPT:
        return "cleared"
    if state == DecisionState.REJECT:
        return "exception"
    return "research"

