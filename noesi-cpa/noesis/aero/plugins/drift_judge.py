# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""drift_judge — the FIXED core: drift_tracker + judge + alerter, made durable.

Domain-blind. It consumes ``aero.expectation`` z-gaps and applies the same
persistence rule the pure ``DriftMonitor`` uses: a sensor only counts as drifting
once its gap has stayed past the band for ``persistence`` cycles running. The
first cycle any sensor sustains, the engine is warned once (``aero.drift``) and
the warning is written to a JSONL receipt — with the cycle, and, if the reader
provided ground truth, the lead time before failure.

Nothing here mentions aerospace. Point the two BLANK organs at a grid seam or a
ledger and this same judge raises the same kind of receipted, non-crying-wolf
warning.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import TYPE_CHECKING

import numpy as np

from uxok import ConfigField, Plugin, event

if TYPE_CHECKING:
    from uxok.protocols import Event as EventType

logger = logging.getLogger(__name__)


class DriftJudge(Plugin):
    """Sustained-drift gate: warns once per engine, receipts every warning."""

    def __init__(self) -> None:
        super().__init__(
            name="drift_judge",
            events_published={"aero.drift"},
            config_schema={
                "z_threshold": ConfigField(float, 4.0, "healthy-wobbles a gap must exceed"),
                "persistence": ConfigField(int, 5, "consecutive cycles before it counts"),
                "receipts_path": ConfigField(str, "", "JSONL warning log ('' = don't write)"),
            },
        )
        self._streak: dict[int, np.ndarray] = {}
        self._warned: set[int] = set()

    async def on_start(self) -> None:
        self._z = self.config("z_threshold")
        self._persist = self.config("persistence")
        receipts = self.config("receipts_path")
        self._receipts = Path(receipts) if receipts else None
        if self._receipts is not None:
            self._receipts.parent.mkdir(parents=True, exist_ok=True)
        await self.register_hook("drift.report", self._report)

    async def get_state(self) -> dict:
        return {"warned": sorted(self._warned)}

    async def restore_state(self, state: dict) -> None:
        self._warned = set(state.get("warned", []))

    async def _report(self) -> dict:
        return {"warned_engines": sorted(self._warned)}

    @event("aero.engine_start")
    async def _reset(self, ev: EventType) -> None:
        self._streak.pop(ev.data["engine"], None)

    @event("aero.expectation")
    async def _on_expectation(self, ev: EventType) -> None:
        eng = ev.data["engine"]
        if ev.data.get("refused") or eng in self._warned:
            return  # honest silence on a refusal; warn only once per engine
        gap = np.asarray(ev.data["gap"])
        streak = self._streak.get(eng)
        if streak is None or streak.shape != gap.shape:
            streak = np.zeros_like(gap)
        streak = np.where(np.abs(gap) > self._z, streak + 1, 0.0)
        self._streak[eng] = streak
        if not (streak >= self._persist).any():
            return

        self._warned.add(eng)
        truth = ev.data.get("truth") or {}
        lead = truth.get("failure", 0) - ev.data["cycle"] if truth else None
        record = {
            "engine": eng,
            "warning_cycle": ev.data["cycle"],
            "score": ev.data.get("score"),
            "lead_time": lead,
            "tick": self.core.tick,
        }
        if self._receipts is not None:
            with self._receipts.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(record, ensure_ascii=False) + "\n")
        await self.emit("aero.drift", record)
