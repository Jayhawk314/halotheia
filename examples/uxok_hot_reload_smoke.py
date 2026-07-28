# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""Prove a configured Halotheia lab survives an actual uxok source reload."""

from __future__ import annotations

import asyncio
from pathlib import Path

from uxok import Core

from halotheia import Capability, ClaimEnvelope, CouncilWiring, EvidenceRef, WiringLab
from halotheia.contracts import Stance
from halotheia.gates import CallableGate, EvidenceGroundingGate, GateObservation
from halotheia.uxok_wiring_plugin import HalotheiaWiringPlugin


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
    source_path = Path(__file__).resolve().parents[1] / "halotheia" / "uxok_wiring_plugin.py"

    async with Core() as core:
        await core.register_plugin(HalotheiaWiringPlugin(lab, CouncilWiring()))
        original = await core.get_capability("halotheia.wiring_lab")
        original_id = original.metadata.id

        await core.load_plugin(source_path.read_text(), str(source_path))
        reloaded = await core.get_capability("halotheia.wiring_lab")
        evaluation = await reloaded.evaluate(claim)
        print(evaluation.decision.state.value, original_id == reloaded.metadata.id)


if __name__ == "__main__":
    asyncio.run(main())
