# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""Pluggable objective functions for comparing wiring styles."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from .contracts import Decision, DecisionState, ReceiptStatus


class Objective(Protocol):
    name: str

    def score(self, decision: Decision, expected: DecisionState | None = None) -> float: ...


@dataclass(frozen=True)
class WeightedObjective:
    """An explicitly provisional scalarization, not a claim of optimality."""

    name: str = "balanced"
    correctness_weight: float = 5.0
    receipt_weight: float = 2.0
    latency_weight: float = 0.001
    error_weight: float = 1.0
    quarantine_credit: float = 0.35

    def score(self, decision: Decision, expected: DecisionState | None = None) -> float:
        correctness = 0.0
        if expected is not None:
            if decision.state == expected:
                correctness = 1.0
            elif decision.state == DecisionState.QUARANTINE:
                correctness = self.quarantine_credit
            else:
                correctness = -1.0
        errors = sum(receipt.status == ReceiptStatus.ERROR for receipt in decision.receipts)
        return (
            self.correctness_weight * correctness
            + self.receipt_weight * decision.complete_receipt_fraction
            - self.latency_weight * decision.duration_ms
            - self.error_weight * errors
        )


SAFETY_FIRST = WeightedObjective(
    name="safety_first",
    correctness_weight=10.0,
    receipt_weight=4.0,
    latency_weight=0.0001,
    error_weight=3.0,
    quarantine_credit=0.7,
)

EXPLORATION_FIRST = WeightedObjective(
    name="exploration_first",
    correctness_weight=3.0,
    receipt_weight=1.0,
    latency_weight=0.01,
    error_weight=0.5,
    quarantine_credit=0.1,
)

