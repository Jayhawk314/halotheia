# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

from __future__ import annotations

import pytest

pronoia = pytest.importorskip("pronoia", reason="install the real engine first: pip install -e ./operadum")

from pronoia.honest_rank import grounding_of

from halotheia import Capability, ClaimEnvelope, CouncilWiring, DecisionState, EvidenceRef, WiringLab
from halotheia.contracts import Stance
from halotheia.gates import CallableGate, EvidenceGroundingGate, GateObservation, PronoiaHonestyGate


def test_real_pronoia_honesty_function_can_supply_receipt():
    text = "A relates_to C"
    claim = ClaimEnvelope.create(
        text=text,
        evidence=(EvidenceRef.from_content("file", "graph", text),),
    )
    lab = WiringLab(
        [
            EvidenceGroundingGate(),
            PronoiaHonestyGate(grounding_of),
            CallableGate(
                "category",
                Capability.STRUCTURE,
                lambda claim: GateObservation(Stance.SUPPORT, "PATH", 0.9),
            ),
        ]
    )
    decision = lab.evaluate(claim, CouncilWiring()).decision
    assert decision.state == DecisionState.ACCEPT
    honesty = next(receipt for receipt in decision.receipts if receipt.capability == Capability.HONESTY)
    assert honesty.native_verdict == "HONEST"
    assert honesty.witness["grounding"] == 1.0
