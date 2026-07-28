# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""Hot-swap: replace the judge mid-run; identity and verdict counts survive the swap."""

from __future__ import annotations

import asyncio
from pathlib import Path

from uxok import Core, Plugin, event

from noesis.plugins.judge import Judge
from noesis.plugins.memory import Memory
from noesis.plugins.proposer import Composer
from noesis.plugins.workspace import Workspace

SEED = Path(__file__).resolve().parent.parent / "seeds" / "materials.json"
STRICT_JUDGE = Path(__file__).resolve().parent.parent / "noesis" / "payloads" / "strict_judge.py"


class VerdictCollector(Plugin):
    def __init__(self) -> None:
        super().__init__(name="verdict_collector")
        self.verdicts: list[dict] = []

    @event("cognition.verdict")
    async def _on_verdict(self, ev) -> None:  # noqa: ANN001
        self.verdicts.append(ev.data)

    async def wait_for(self, count: int, timeout: float = 5.0) -> None:
        for _ in range(int(timeout / 0.05)):
            if len(self.verdicts) >= count:
                return
            await asyncio.sleep(0.05)
        raise AssertionError(f"only {len(self.verdicts)} verdicts after {timeout}s")


def _proposal(source: str, via: str, target: str, confidence: float) -> dict:
    return {
        "source": source, "target": target, "relation": "is_a",
        "confidence": confidence, "proposer": "test", "rationale": f"c={confidence}",
        "evidence": [[source, via, "is_a"], [via, target, "is_a"]],
    }


async def test_judge_hot_swap_preserves_identity_and_state():
    configs = {"workspace": {"seed_path": str(SEED)}}
    async with Core(plugin_configs=configs) as core:
        workspace, collector = Workspace(), VerdictCollector()
        await core.register_plugin(workspace)
        judge = Judge()
        for p in (judge, Composer(), Memory(), collector):
            await core.register_plugin(p)
        original_id = judge.metadata.id

        # Weak but honest: claimed 0.10 <= evidence support 0.931 -> stock judge AGREEs.
        await collector.emit(
            "cognition.proposal", _proposal("copper", "metal", "conductor", 0.10)
        )
        await collector.wait_for(1)
        assert collector.verdicts[0]["verdict"] == "AGREE"

        # Hot-swap in the strict judge (same name -> zero-downtime swap).
        await core.load_plugin(STRICT_JUDGE.read_text(), origin=str(STRICT_JUDGE))
        swapped = await core.get_plugin("judge")
        assert swapped is not None
        assert swapped.metadata.id == original_id  # identity preserved across swap

        # A fresh weak proposal (not yet in the graph) now dies at the strict floor (0.5).
        await collector.emit(
            "cognition.proposal", _proposal("silicon", "semiconductor", "material", 0.10)
        )
        await collector.wait_for(2)
        assert collector.verdicts[1]["verdict"] == "REJECT"
        assert "strict floor" in collector.verdicts[1]["reasons"][0]

        # State carried across the swap: counts include the pre-swap AGREE.
        counts = await swapped.hook("judge.report", firstresult=True)
        assert counts.get("AGREE", 0) >= 1
        assert counts.get("REJECT", 0) >= 1
