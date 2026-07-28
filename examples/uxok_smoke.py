# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""Smoke-test Halotheia as a live uxok capability (Python 3.12+)."""

from __future__ import annotations

import asyncio

from uxok import Core

from halotheia import Capability, ClaimEnvelope, CouncilWiring, EvidenceRef, WiringLab
from halotheia.contracts import Stance
from halotheia.gates import CallableGate, EvidenceGroundingGate, GateObservation
from halotheia.uxok_host import WiringLabPlugin


async def main() -> None:
    support = lambda native: (lambda claim: GateObservation(Stance.SUPPORT, native, 0.9))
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
    async with Core() as core:
        await core.register_plugin(WiringLabPlugin(lab, CouncilWiring()))
        provider = await core.get_capability("halotheia.wiring_lab")
        evaluation = await provider.evaluate(claim)
        print(evaluation.decision.state.value)


if __name__ == "__main__":
    asyncio.run(main())
