# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""The falsifiability anchor: full recovery of the entailed closure, nothing invented."""

from __future__ import annotations

from noesis.graphstore import MiniGraph
from noesis.scoreboard import _DEFAULT_SEED, run_scoreboard


async def test_scoreboard_perfect_recall_and_precision():
    result = await run_scoreboard(timeout=25.0)
    assert result["converged"], "loop did not reach a quiet state in time"
    assert result["recall"] == 1.0, f"missed: {result['missed']}"
    assert result["precision"] == 1.0, f"invented: {result['invented']}"


def test_ground_truth_is_nonempty():
    entailed = MiniGraph.from_json(_DEFAULT_SEED).transitive_closure()
    assert len(entailed) >= 10  # the seed must actually entail structure worth finding
