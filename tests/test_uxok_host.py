# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

from __future__ import annotations

import asyncio

import pytest

uxok = pytest.importorskip("uxok")

from halotheia import Capability, ClaimEnvelope, CouncilWiring, DecisionState, EvidenceRef, WiringLab
from halotheia.contracts import Stance
from halotheia.gates import CallableGate, EvidenceGroundingGate, GateObservation
from halotheia.uxok_host import WiringLabPlugin


def test_wiring_lab_is_a_uxok_capability():
    async def scenario():
        support = lambda name: (lambda claim: GateObservation(Stance.SUPPORT, name, 0.9))
        lab = WiringLab(
            [
                EvidenceGroundingGate(),
                CallableGate("honesty", Capability.HONESTY, support("HONEST")),
                CallableGate("category", Capability.STRUCTURE, support("PATH")),
            ]
        )
        claim = ClaimEnvelope.create(
            text="A relates_to C",
            evidence=(EvidenceRef.from_content("file", "graph", "A -> B -> C"),),
        )
        async with uxok.Core() as core:
            await core.register_plugin(WiringLabPlugin(lab, CouncilWiring()))
            provider = await core.get_capability("halotheia.wiring_lab")
            evaluation = await provider.evaluate(claim)
            assert evaluation.decision.state == DecisionState.ACCEPT

    asyncio.run(scenario())
