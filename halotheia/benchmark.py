# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""Held-out scenario harness for comparing wiring styles and objectives."""

from __future__ import annotations

from dataclasses import dataclass
from statistics import mean
from typing import Iterable, Mapping

from .contracts import ClaimEnvelope, DecisionState, ReceiptStatus
from .lab import Evaluation, WiringLab
from .objectives import Objective
from .wirings import Wiring


@dataclass(frozen=True)
class Scenario:
    name: str
    claim: ClaimEnvelope
    expected: DecisionState


@dataclass(frozen=True)
class WiringScore:
    wiring: str
    scenarios: int
    exact: int
    accepted: int
    quarantined: int
    rejected: int
    errors: int
    mean_receipt_fraction: float
    mean_duration_ms: float
    objective_scores: Mapping[str, float]


@dataclass(frozen=True)
class BenchmarkReport:
    scores: Mapping[str, WiringScore]
    evaluations: Mapping[str, Mapping[str, Evaluation]]

    def leaders(self, objective_name: str) -> tuple[str, ...]:
        ranked = sorted(
            self.scores.values(),
            key=lambda score: score.objective_scores[objective_name],
            reverse=True,
        )
        return tuple(score.wiring for score in ranked)


def benchmark(
    lab: WiringLab,
    scenarios: Iterable[Scenario],
    wirings: Iterable[Wiring],
    objectives: Iterable[Objective],
) -> BenchmarkReport:
    scenarios = tuple(scenarios)
    wirings = tuple(wirings)
    objectives = tuple(objectives)
    all_evaluations: dict[str, dict[str, Evaluation]] = {}
    scores: dict[str, WiringScore] = {}

    for wiring in wirings:
        evaluations = {
            scenario.name: lab.evaluate(scenario.claim, wiring)
            for scenario in scenarios
        }
        all_evaluations[wiring.name] = evaluations
        decisions = [evaluation.decision for evaluation in evaluations.values()]
        expected = {scenario.name: scenario.expected for scenario in scenarios}
        objective_scores = {
            objective.name: sum(
                objective.score(evaluations[scenario.name].decision, scenario.expected)
                for scenario in scenarios
            )
            for objective in objectives
        }
        scores[wiring.name] = WiringScore(
            wiring=wiring.name,
            scenarios=len(scenarios),
            exact=sum(
                evaluations[name].decision.state == expected[name]
                for name in evaluations
            ),
            accepted=sum(decision.state == DecisionState.ACCEPT for decision in decisions),
            quarantined=sum(decision.state == DecisionState.QUARANTINE for decision in decisions),
            rejected=sum(decision.state == DecisionState.REJECT for decision in decisions),
            errors=sum(
                receipt.status == ReceiptStatus.ERROR
                for decision in decisions
                for receipt in decision.receipts
            ),
            mean_receipt_fraction=mean(
                decision.complete_receipt_fraction for decision in decisions
            ) if decisions else 1.0,
            mean_duration_ms=mean(decision.duration_ms for decision in decisions) if decisions else 0.0,
            objective_scores=objective_scores,
        )

    return BenchmarkReport(scores, all_evaluations)
