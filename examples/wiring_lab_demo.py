# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""Compare four wirings over the same claim and gates."""

from __future__ import annotations

from halotheia import (
    AdaptiveWiring,
    AdversarialWiring,
    Capability,
    ClaimEnvelope,
    CouncilWiring,
    SequentialWiring,
    WiringLab,
)
from halotheia.contracts import GateRole, Stance
from halotheia.gates import CallableGate, EvidenceGroundingGate, GateObservation


def support(native: str):
    return lambda claim: GateObservation(Stance.SUPPORT, native, confidence=0.9)


claim = ClaimEnvelope.create(
    text="A relates_to C through witnessed composition",
    subject="A",
    relation="relates_to",
    obj="C",
    proposer="optimus",
    risk=0.2,
    evidence=(),
)

lab = WiringLab(
    [
        EvidenceGroundingGate(),
        CallableGate("pronoia", Capability.HONESTY, support("HONEST"), role=GateRole.SKEPTIC),
        CallableGate("category", Capability.STRUCTURE, support("PATH_FOUND"), cost_tier=2),
    ]
)

for name, evaluation in lab.compare(
    claim,
    [SequentialWiring(), CouncilWiring(), AdversarialWiring(), AdaptiveWiring()],
).items():
    decision = evaluation.decision
    print(f"{name:12} {decision.state.value:10} receipts={len(decision.receipts)}")
    for reason in decision.reasons:
        print(f"  {reason}")

