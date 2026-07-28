# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""FIXED organ: validate, deduplicate, and durably receipt seam verdicts."""

from __future__ import annotations

from collections import Counter
import json
from pathlib import Path
from typing import TYPE_CHECKING

from uxok import ConfigField, Plugin, event

from noesis.seam.verdict import SeamVerdict

if TYPE_CHECKING:
    from uxok.protocols import Event as EventType


class SeamLedger(Plugin):
    """The shared honesty boundary; it never reinterprets domain evidence."""

    def __init__(self) -> None:
        super().__init__(
            name="seam_ledger",
            requires={"seam_candidates"},
            events_published={"seam.verdict", "seam.rejected", "seam.ledger_end"},
            config_schema={
                "receipts_path": ConfigField(str, "", "JSONL ledger (blank = memory only)"),
            },
        )
        self._seen: set[str] = set()
        self._counts: Counter = Counter()
        self._rejected = 0

    async def on_start(self) -> None:
        configured = self.config("receipts_path")
        self._path = Path(configured) if configured else None
        if self._path is not None:
            self._path.parent.mkdir(parents=True, exist_ok=True)
        await self.register_hook("seam.report", self._report)

    async def get_state(self) -> dict:
        return {
            "seen": sorted(self._seen),
            "counts": dict(self._counts),
            "rejected": self._rejected,
        }

    async def restore_state(self, state: dict) -> None:
        self._seen = set(state.get("seen", []))
        self._counts = Counter(state.get("counts", {}))
        self._rejected = int(state.get("rejected", 0))

    async def _report(self) -> dict:
        return {
            "counts": dict(self._counts),
            "accepted": sum(self._counts.values()),
            "rejected": self._rejected,
        }

    def _append(self, record: dict) -> None:
        if self._path is None:
            return
        with self._path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(record, ensure_ascii=False, allow_nan=False) + "\n")

    @event("seam.candidate")
    async def _on_candidate(self, ev: EventType) -> None:
        try:
            verdict = SeamVerdict.from_dict(ev.data)
        except (KeyError, TypeError, ValueError) as exc:
            self._rejected += 1
            record = {
                "verdict": "ERROR",
                "reason": f"invalid seam candidate: {exc}",
                "tick": self.core.tick,
            }
            self._append(record)
            await self.emit("seam.rejected", record)
            return

        if verdict.receipt_id in self._seen:
            return
        self._seen.add(verdict.receipt_id)
        self._counts[verdict.verdict] += 1
        record = verdict.to_dict()
        record["tick"] = self.core.tick
        self._append(record)
        await self.emit("seam.verdict", record)

    @event("seam.stream_end")
    async def _on_end(self, ev: EventType) -> None:
        report = await self._report()
        report.update(ev.data)
        await self.emit("seam.ledger_end", report)
