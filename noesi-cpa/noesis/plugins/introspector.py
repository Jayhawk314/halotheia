# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""Introspector — the inner monologue made visible.

Subscribes to the whole ``cognition.*`` stream and prints one compact line per
thought. Pure observation: it holds no state the loop needs and can be evicted
or hot-swapped without consequence — silence the monologue, cognition
continues.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from uxok import ConfigField, Plugin, event

if TYPE_CHECKING:
    from uxok.protocols import Event as EventType

_VERDICT_MARKS = {"AGREE": "+", "REJECT": "-", "ORPHAN": "?", "HOLLOW": "~"}


class Introspector(Plugin):
    """Prints the stream of consciousness, one line per cognitive event."""

    def __init__(self) -> None:
        super().__init__(
            name="introspector",
            config_schema={
                "show_idle": ConfigField(bool, False, "print quiet cycles too"),
            },
        )

    def _say(self, text: str) -> None:
        print(f"[t{self.core.tick:>6}] {text}")  # noqa: T201 — the monologue is the point

    @event("cognition.gap")
    async def _gap(self, ev: EventType) -> None:
        g = ev.data
        self._say(f"gap      {g['source']} -{g['relation']}-> {g['target']} (via {g['via']})")

    @event("cognition.proposal")
    async def _proposal(self, ev: EventType) -> None:
        p = ev.data
        self._say(
            f"propose  {p['source']} -{p['relation']}-> {p['target']}"
            f" @{p['confidence']:.3f} [{p['proposer']}]"
        )

    @event("cognition.verdict")
    async def _verdict(self, ev: EventType) -> None:
        p, v = ev.data["proposal"], ev.data["verdict"]
        mark = _VERDICT_MARKS.get(v, " ")
        self._say(
            f"judge {mark}  {v:<6} {p['source']} -{p['relation']}-> {p['target']}"
            f" [{p['proposer']}] {ev.data['reasons'][0]}"
        )

    @event("cognition.remembered")
    async def _remembered(self, ev: EventType) -> None:
        s, t, r = ev.data["edge"]
        self._say(f"keep     {s} -{r}-> {t} (from {ev.data['proposer']})")

    @event("cognition.idle")
    async def _idle(self, ev: EventType) -> None:
        if self.config("show_idle"):
            self._say("idle     nothing new under this sun")

    @event("watcher.reloaded")
    async def _reloaded(self, ev: EventType) -> None:
        self._say(f"reload   {ev.data['origin']}")

    @event("supervisor.evicted")
    async def _evicted(self, ev: EventType) -> None:
        self._say(f"evict    {ev.data['plugin_name']}")
