# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""Memory — the honesty gate made durable: persists AGREE, receipts everything.

Subscribes to ``cognition.verdict``. An AGREE writes the edge into the
workspace (the only caller of ``write_edge``) stamped with proposer provenance
and the kernel tick. Every verdict — kept or killed — is appended to a JSONL
receipt log, so any edge in the graph can be traced back to who proposed it,
what evidence carried it, and which gate it passed.

Also keeps the per-proposer scoreboard: how often each proposal source
survives judgment. That number is the honest measure of the LLM organ.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import TYPE_CHECKING

from uxok import ConfigField, Plugin, event

from noesis.graphstore import Edge

if TYPE_CHECKING:
    from uxok.protocols import Event as EventType

logger = logging.getLogger(__name__)


class Memory(Plugin):
    """Writes what survived; remembers why everything else didn't."""

    def __init__(self) -> None:
        super().__init__(
            name="memory",
            requires={"workspace"},
            events_published={"cognition.remembered"},
            config_schema={
                "receipts_path": ConfigField(str, "", "JSONL verdict log ('' = don't write)"),
            },
        )
        self._by_proposer: dict[str, dict[str, int]] = {}

    async def on_start(self) -> None:
        self._workspace = await self.get_capability("workspace")
        receipts = self.config("receipts_path")
        self._receipts = Path(receipts) if receipts else None
        if self._receipts is not None:
            self._receipts.parent.mkdir(parents=True, exist_ok=True)
        await self.register_hook("memory.report", self._report)

    async def get_state(self) -> dict:
        return {"by_proposer": self._by_proposer}

    async def restore_state(self, state: dict) -> None:
        self._by_proposer = state.get("by_proposer", {})

    async def _report(self) -> dict:
        """Per-proposer verdict counts — each organ's survival rate."""
        return {k: dict(v) for k, v in self._by_proposer.items()}

    @event("cognition.verdict")
    async def _on_verdict(self, ev: EventType) -> None:
        proposal, verdict = ev.data["proposal"], ev.data["verdict"]
        proposer = proposal.get("proposer", "unknown")
        counts = self._by_proposer.setdefault(proposer, {})
        counts[verdict] = counts.get(verdict, 0) + 1

        if self._receipts is not None:
            with self._receipts.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(ev.data, ensure_ascii=False) + "\n")

        if verdict != "AGREE":
            return
        edge = Edge(
            source=proposal["source"],
            target=proposal["target"],
            relation=proposal["relation"],
            confidence=proposal["confidence"],
            provenance=proposer,
            tick=ev.data.get("tick", self.core.tick),
        )
        await self._workspace.write_edge(edge)
        await self.emit(
            "cognition.remembered",
            {"edge": [edge.source, edge.target, edge.relation], "proposer": proposer},
        )
