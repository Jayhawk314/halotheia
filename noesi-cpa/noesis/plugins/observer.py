# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""Observer — the attention organ: scans the workspace for structural gaps.

Runs on a self-rescheduling hook (the uxok heartbeat pattern): every
``interval_seconds`` it asks the workspace for 2-hop composition gaps and
announces the fresh ones as ``cognition.gap``. It proposes nothing itself —
proposers subscribe to gaps; the observer only directs attention.

A gap is announced once. The seen-set survives hot reload, so a swapped-in
observer doesn't re-announce everything.
"""

from __future__ import annotations

import logging

from uxok import ConfigField, Plugin

logger = logging.getLogger(__name__)


class Observer(Plugin):
    """Finds what the graph implies but does not yet contain."""

    def __init__(self) -> None:
        super().__init__(
            name="observer",
            requires={"workspace"},
            events_published={"cognition.gap", "cognition.idle"},
            config_schema={
                "interval_seconds": ConfigField(float, 0.5, "scan period, in seconds"),
                "max_gaps_per_cycle": ConfigField(int, 8, "attention budget per scan"),
            },
        )
        self._seen: set[tuple[str, str, str]] = set()

    async def on_start(self) -> None:
        self._workspace = await self.get_capability("workspace")
        self._interval = max(1, int(self.config("interval_seconds") * self.core.config.tick_rate))
        await self.register_hook("observer.scan", self._scan)
        self.hook("observer.scan", at_tick=self.core.tick + self._interval)

    async def get_state(self) -> dict:
        return {"seen": [list(k) for k in self._seen]}

    async def restore_state(self, state: dict) -> None:
        self._seen = {tuple(k) for k in state.get("seen", [])}

    async def _scan(self) -> None:
        budget = self.config("max_gaps_per_cycle")
        announced = 0
        for gap in self._workspace.two_hop_gaps():
            key = (gap["source"], gap["target"], gap["relation"])
            if key in self._seen:
                continue
            self._seen.add(key)
            await self.emit("cognition.gap", gap)
            announced += 1
            if announced >= budget:
                break
        if announced == 0:
            # Quiet cycle — tell anyone tracking convergence (scoreboard, introspector).
            await self.emit("cognition.idle", {"tick": self.core.tick})
        # Self-rescheduling heartbeat: the handler re-arms itself.
        self.hook("observer.scan", at_tick=self.core.tick + self._interval)
