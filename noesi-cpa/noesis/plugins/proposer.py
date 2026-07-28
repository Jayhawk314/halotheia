# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""Composer — the deterministic proposal organ: closes compositions.

Subscribes to ``cognition.gap`` and proposes the direct edge the gap implies,
with confidence equal to the product of the supporting edges' confidences (the
multiplicative quantale KOMPOSOS uses). Every proposal cites its evidence —
the judge will check those citations, not trust them.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

from uxok import Plugin, event

if TYPE_CHECKING:
    from uxok.protocols import Event as EventType

logger = logging.getLogger(__name__)


class Composer(Plugin):
    """Proposes A -r-> C whenever A -r-> B -r-> C exists."""

    def __init__(self) -> None:
        super().__init__(
            name="composer",
            requires={"workspace"},
            events_published={"cognition.proposal"},
        )

    async def on_start(self) -> None:
        self._workspace = await self.get_capability("workspace")

    @event("cognition.gap")
    async def _on_gap(self, ev: EventType) -> None:
        gap = ev.data
        confidence = 1.0
        for source, target, relation in gap["evidence"]:
            edge = self._workspace.get_edge(source, target, relation)
            if edge is None:
                return  # evidence vanished between scan and dispatch; let it go
            confidence *= edge.confidence
        await self.emit(
            "cognition.proposal",
            {
                "source": gap["source"],
                "target": gap["target"],
                "relation": gap["relation"],
                "confidence": round(confidence, 6),
                "proposer": "composer",
                "rationale": f"composition via {gap['via']}",
                "evidence": gap["evidence"],
            },
        )
