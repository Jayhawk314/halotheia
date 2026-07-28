# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""Live check: Claude Code (headless CLI) proposes; the symbolic judge decides.

Boots a minimal core with ONLY the agent conjecturer as proposer (no composer,
no observer), hand-feeds it one gap, and prints the proposal and verdict.
Costs one headless Claude turn on the local subscription.
"""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path

from uxok import Core, Plugin, event

from noesis.plugins.agent_conjecturer import AgentConjecturer
from noesis.plugins.judge import Judge
from noesis.plugins.memory import Memory
from noesis.plugins.workspace import Workspace

REPO = Path(__file__).resolve().parent.parent


class Probe(Plugin):
    def __init__(self) -> None:
        super().__init__(name="probe")
        self.done = asyncio.Event()
        self.proposal: dict | None = None
        self.verdict: dict | None = None

    @event("cognition.proposal")
    async def _p(self, ev) -> None:  # noqa: ANN001
        self.proposal = ev.data

    @event("cognition.verdict")
    async def _v(self, ev) -> None:  # noqa: ANN001
        self.verdict = ev.data
        self.done.set()


async def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    configs = {
        "workspace": {"seed_path": str(REPO / "seeds" / "materials.json")},
        "agent_conjecturer": {"flush_seconds": 0.5},
    }
    async with Core(plugin_configs=configs) as core:
        probe = Probe()
        await core.register_plugin(Workspace())
        for p in (Judge(), Memory(), AgentConjecturer(), probe):
            await core.register_plugin(p)

        gap = {
            "source": "copper",
            "target": "conductor",
            "relation": "is_a",
            "via": "metal",
            "evidence": [["copper", "metal", "is_a"], ["metal", "conductor", "is_a"]],
        }
        print("feeding gap: copper -is_a-> conductor (via metal)")
        print("spawning headless Claude Code turn (this takes a few seconds)...")
        await probe.emit("cognition.gap", gap)
        try:
            await asyncio.wait_for(probe.done.wait(), timeout=240)
        except TimeoutError:
            print("TIMEOUT: no verdict")
            return 1
        p = probe.proposal
        print(
            f"\nagent proposed: {p['source']} -{p['relation']}-> {p['target']}"
            f" @{p['confidence']} [{p['proposer']}]"
        )
        print(f"rationale     : {p['rationale']}")
        print(f"evidence cited: {p['evidence']}")
        v = probe.verdict
        print(f"\njudge verdict : {v['verdict']} — {v['reasons'][0]}")
        return 0 if v["verdict"] == "AGREE" else 1


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
