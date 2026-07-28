# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""End-to-end: the cognition loop closes gaps, the judge kills bad claims."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path

import pytest
from uxok import Core, Plugin, event

from noesis.plugins.judge import Judge
from noesis.plugins.memory import Memory
from noesis.plugins.observer import Observer
from noesis.plugins.proposer import Composer
from noesis.plugins.workspace import Workspace

SEED = Path(__file__).resolve().parent.parent / "seeds" / "materials.json"


class VerdictCollector(Plugin):
    def __init__(self) -> None:
        super().__init__(name="verdict_collector")
        self.verdicts: list[dict] = []
        self.remembered = asyncio.Event()

    @event("cognition.verdict")
    async def _on_verdict(self, ev) -> None:  # noqa: ANN001
        self.verdicts.append(ev.data)

    @event("cognition.remembered")
    async def _on_remembered(self, ev) -> None:  # noqa: ANN001
        self.remembered.set()


async def _booted_core(tmp_path, with_observer=True):
    configs = {
        "workspace": {"seed_path": str(SEED)},
        "observer": {"interval_seconds": 0.05},
        "memory": {"receipts_path": str(tmp_path / "receipts.jsonl")},
    }
    core = Core(plugin_configs=configs)
    await core.start()
    workspace, collector = Workspace(), VerdictCollector()
    await core.register_plugin(workspace)
    plugins = [Composer(), Judge(), Memory(), collector]
    if with_observer:
        plugins.append(Observer())
    for p in plugins:
        await core.register_plugin(p)
    return core, workspace, collector


async def test_loop_closes_a_composition_gap(tmp_path):
    core, workspace, collector = await _booted_core(tmp_path)
    try:
        await asyncio.wait_for(collector.remembered.wait(), timeout=5.0)
        # copper -is_a-> metal -is_a-> conductor entails copper -is_a-> conductor
        for _ in range(50):
            if workspace.has_edge("copper", "conductor", "is_a"):
                break
            await asyncio.sleep(0.1)
        assert workspace.has_edge("copper", "conductor", "is_a")
        kept = workspace.get_edge("copper", "conductor", "is_a")
        assert kept.provenance == "composer"
        assert kept.confidence == pytest.approx(0.98 * 0.95)
    finally:
        await core.stop()


async def test_receipts_are_written(tmp_path):
    core, _, collector = await _booted_core(tmp_path)
    try:
        await asyncio.wait_for(collector.remembered.wait(), timeout=5.0)
    finally:
        await core.stop()
    receipts = (tmp_path / "receipts.jsonl").read_text().strip().splitlines()
    assert receipts
    first = json.loads(receipts[0])
    assert {"proposal", "verdict", "reasons"} <= first.keys()


async def test_judge_kills_hollow_and_orphan_claims(tmp_path):
    """Inject dishonest proposals directly; none may reach the graph."""
    core, workspace, collector = await _booted_core(tmp_path, with_observer=False)
    try:
        emitter = collector  # any plugin can emit
        cases = {
            "overconfident": {  # valid chain but confidence above evidence support
                "source": "copper", "target": "conductor", "relation": "is_a",
                "confidence": 0.999, "proposer": "test", "rationale": "trust me",
                "evidence": [["copper", "metal", "is_a"], ["metal", "conductor", "is_a"]],
            },
            "fabricated_evidence": {  # cites an edge that does not exist
                "source": "copper", "target": "computer", "relation": "part_of",
                "confidence": 0.5, "proposer": "test", "rationale": "invented",
                "evidence": [["copper", "cpu", "part_of"], ["cpu", "computer", "part_of"]],
            },
            "unknown_endpoint": {
                "source": "unobtainium", "target": "material", "relation": "is_a",
                "confidence": 0.5, "proposer": "test", "rationale": "orphan",
                "evidence": [["copper", "metal", "is_a"]],
            },
        }
        for proposal in cases.values():
            await emitter.emit("cognition.proposal", proposal)
        for _ in range(50):
            if len(collector.verdicts) >= len(cases):
                break
            await asyncio.sleep(0.05)
        verdicts = {v["proposal"]["rationale"]: v["verdict"] for v in collector.verdicts}
        assert verdicts["trust me"] == "HOLLOW"
        assert verdicts["invented"] == "ORPHAN"
        assert verdicts["orphan"] == "ORPHAN"
        assert not workspace.has_edge("copper", "conductor", "is_a")
        assert not workspace.has_edge("copper", "computer", "part_of")
    finally:
        await core.stop()
