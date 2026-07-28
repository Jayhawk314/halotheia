# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

from __future__ import annotations

from halotheia import Capability, ClaimEnvelope, CouncilWiring, DecisionState, EvidenceRef, SequentialWiring, WiringLab
from halotheia.benchmark import Scenario, benchmark
from halotheia.contracts import Stance
from halotheia.gates import CallableGate, EvidenceGroundingGate, GateObservation
from halotheia.objectives import EXPLORATION_FIRST, SAFETY_FIRST


def test_benchmark_keeps_multiple_objectives_visible():
    support = lambda native: (lambda claim: GateObservation(Stance.SUPPORT, native, 0.9))
    lab = WiringLab(
        [
            EvidenceGroundingGate(),
            CallableGate("honesty", Capability.HONESTY, support("HONEST")),
            CallableGate("structure", Capability.STRUCTURE, support("PATH")),
        ]
    )
    text = "A relates_to C"
    claim = ClaimEnvelope.create(
        text=text,
        evidence=(EvidenceRef.from_content("file", "graph", text),),
    )
    report = benchmark(
        lab,
        [Scenario("supported", claim, DecisionState.ACCEPT)],
        [SequentialWiring(), CouncilWiring()],
        [SAFETY_FIRST, EXPLORATION_FIRST],
    )
    assert report.scores["council"].exact == 1
    assert set(report.scores["council"].objective_scores) == {
        "safety_first",
        "exploration_first",
    }
    assert set(report.leaders("safety_first")) == {"sequential", "council"}
