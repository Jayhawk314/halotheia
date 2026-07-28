# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""Scoreboard — the falsifiable benchmark. "It's conscious" is not a metric; this is.

Ground truth is computed, not asserted: the transitive closure of the seed
graph — every edge the 2-hop rule entails at any depth. The loop runs headless
(workspace + observer + composer + judge + memory, no LLM, no watcher) until
two quiet cycles, then we score what memory kept:

    recall    = kept ∩ entailed / entailed     (did it find the real structure?)
    precision = kept ∩ entailed / kept          (did it invent anything?)

A sound judge + complete observer scores 1.0 / 1.0. Break either — hide the
coherence tier, cap the observer's budget too low — and the number drops.
The number tracks reality; that is the whole point.

Run:  python -m noesis.scoreboard [seed.json]
"""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path

from uxok import Core, Plugin, event

from noesis.graphstore import MiniGraph
from noesis.plugins.judge import Judge
from noesis.plugins.memory import Memory
from noesis.plugins.observer import Observer
from noesis.plugins.proposer import Composer
from noesis.plugins.workspace import Workspace

_DEFAULT_SEED = Path(__file__).resolve().parent.parent / "seeds" / "materials.json"


class ConvergenceProbe(Plugin):
    """Signals `done` after two consecutive quiet observer cycles."""

    def __init__(self, done: asyncio.Event) -> None:
        super().__init__(name="convergence_probe")
        self._done = done
        self._quiet = 0

    @event("cognition.idle")
    async def _on_idle(self, ev) -> None:  # noqa: ANN001
        self._quiet += 1
        if self._quiet >= 2:
            self._done.set()

    @event("cognition.gap")
    async def _on_gap(self, ev) -> None:  # noqa: ANN001
        self._quiet = 0


async def run_scoreboard(seed_path: str | Path = _DEFAULT_SEED, timeout: float = 30.0) -> dict:
    """Run the loop to convergence on the seed; score kept edges vs entailment."""
    seed_path = Path(seed_path)
    entailed = MiniGraph.from_json(seed_path).transitive_closure()

    done = asyncio.Event()
    configs = {
        "workspace": {"seed_path": str(seed_path)},
        "observer": {"interval_seconds": 0.05, "max_gaps_per_cycle": 8},
    }
    async with Core(plugin_configs=configs) as core:
        workspace = Workspace()
        await core.register_plugin(workspace)
        for plugin in (Composer(), Judge(), Memory(), Observer(), ConvergenceProbe(done)):
            await core.register_plugin(plugin)
        try:
            await asyncio.wait_for(done.wait(), timeout=timeout)
        except TimeoutError:
            pass  # score whatever was recovered before the deadline
        kept = {e.key for e in workspace.edges() if e.provenance != "seed"}

    true_positives = kept & entailed
    recall = len(true_positives) / len(entailed) if entailed else 1.0
    precision = len(true_positives) / len(kept) if kept else 1.0
    return {
        "entailed": len(entailed),
        "kept": len(kept),
        "true_positives": len(true_positives),
        "invented": sorted(kept - entailed),
        "missed": sorted(entailed - kept),
        "recall": recall,
        "precision": precision,
        "converged": done.is_set(),
    }


async def main() -> int:
    seed = sys.argv[1] if len(sys.argv) > 1 else _DEFAULT_SEED
    result = await run_scoreboard(seed)
    print(f"entailed edges : {result['entailed']}")  # noqa: T201
    print(f"kept edges     : {result['kept']}")  # noqa: T201
    print(f"recall         : {result['recall']:.3f}")  # noqa: T201
    print(f"precision      : {result['precision']:.3f}")  # noqa: T201
    if result["missed"]:
        print(f"missed         : {result['missed']}")  # noqa: T201
    if result["invented"]:
        print(f"invented       : {result['invented']}")  # noqa: T201
    ok = result["recall"] == 1.0 and result["precision"] == 1.0
    print("PASS" if ok else "FAIL")  # noqa: T201
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
