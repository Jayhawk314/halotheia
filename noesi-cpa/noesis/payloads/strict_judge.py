# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""Hot-swap payload — a stricter judge, same name, same verdict vocabulary.

Load while the host runs (the conductor/test does it via ``kernel.lifecycle``,
or copy it over ``noesis/plugins/judge.py`` and let the watcher pick it up).
Because it declares ``name="judge"``, uxok performs a zero-downtime swap: the
plugin UUID is preserved and the verdict counts carry across via
``get_state``/``restore_state``.

Differences from the stock judge: a much higher confidence floor, and duplicate
proposals get graded as HOLLOW rather than REJECT (so they show up loudly in
the monologue). It is deliberately opinionated — the point of the demo is that
the *policy* changed mid-flight while the loop kept running.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

from uxok import ConfigField, Plugin, event

from noesis.graphstore import TRANSITIVE_RELATIONS

if TYPE_CHECKING:
    from uxok.protocols import Event as EventType

logger = logging.getLogger(__name__)

_REQUIRED_FIELDS = ("source", "target", "relation", "confidence", "proposer", "evidence")


class StrictJudge(Plugin):
    """A pickier watcher: same gate, higher bar."""

    def __init__(self) -> None:
        super().__init__(
            name="judge",  # same name -> hot-swaps the live judge
            requires={"workspace"},
            events_published={"cognition.verdict"},
            config_schema={
                "min_confidence": ConfigField(float, 0.5, "strict floor"),
                "confidence_slack": ConfigField(float, 1e-6, "tolerance vs evidence support"),
            },
        )
        self._counts: dict[str, int] = {}

    async def on_start(self) -> None:
        self._workspace = await self.get_capability("workspace")
        await self.register_hook("judge.report", self._report)

    async def get_state(self) -> dict:
        return {"counts": dict(self._counts)}

    async def restore_state(self, state: dict) -> None:
        self._counts = dict(state.get("counts", {}))

    async def _report(self) -> dict:
        return dict(self._counts)

    @event("cognition.proposal")
    async def _on_proposal(self, ev: EventType) -> None:
        proposal = ev.data
        verdict, reasons = self._grade(proposal)
        self._counts[verdict] = self._counts.get(verdict, 0) + 1
        await self.emit(
            "cognition.verdict",
            {"proposal": proposal, "verdict": verdict, "reasons": reasons, "tick": self.core.tick},
        )

    def _grade(self, proposal: dict) -> tuple[str, list[str]]:
        missing = [f for f in _REQUIRED_FIELDS if f not in proposal]
        if missing:
            return "REJECT", [f"malformed: missing {missing}"]
        source, target = proposal["source"], proposal["target"]
        relation, claimed = proposal["relation"], proposal["confidence"]
        if source == target:
            return "REJECT", ["self-loop"]
        if not isinstance(claimed, (int, float)) or not 0.0 < claimed <= 1.0:
            return "REJECT", [f"confidence {claimed!r} outside (0, 1]"]
        if self._workspace.has_edge(source, target, relation):
            return "HOLLOW", ["duplicate: proposing what is already known is empty"]
        if claimed < self.config("min_confidence"):
            return "REJECT", [f"strict floor: {claimed} < {self.config('min_confidence')}"]

        if not self._workspace.has_object(source) or not self._workspace.has_object(target):
            return "ORPHAN", ["endpoint not in workspace"]
        evidence = []
        for cited in proposal["evidence"]:
            edge = self._workspace.get_edge(*cited)
            if edge is None:
                return "ORPHAN", [f"cited evidence {cited} not in workspace"]
            evidence.append(edge)
        if not evidence:
            return "ORPHAN", ["no evidence cited"]

        chain_ok = (
            all(e.relation == relation for e in evidence)
            and relation in TRANSITIVE_RELATIONS
            and evidence[0].source == source
            and evidence[-1].target == target
            and all(a.target == b.source for a, b in zip(evidence, evidence[1:]))
        )
        if not chain_ok:
            return "HOLLOW", ["evidence does not chain source->target under this relation"]
        supported = 1.0
        for e in evidence:
            supported *= e.confidence
        if claimed > supported + self.config("confidence_slack"):
            return "HOLLOW", [
                f"claimed confidence {claimed} exceeds evidence support {supported:.6f}"
            ]
        return "AGREE", [f"grounded in {len(evidence)} edges, support {supported:.6f} (strict)"]
