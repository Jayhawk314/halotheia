# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""Judge — the watcher: every proposal passes this gate or dies.

Tiered verdicts use KOMPOSOS COG's vocabulary:

- **REJECT** — malformed, self-loop, or already known (nothing to learn).
- **ORPHAN** — endpoints or cited evidence don't exist in the workspace:
  the claim floats free of everything we know.
- **HOLLOW** — evidence exists but doesn't carry the claim: the cited edges
  don't chain from source to target, the relation doesn't follow from the
  evidence relations, or the claimed confidence exceeds what the evidence
  supports (you cannot be more certain than your reasons).
- **AGREE** — grounded, coherent, novel. Memory may keep it.

The judge never trusts the proposer — least of all the LLM. Rationales are
decoration; only checkable structure counts. It holds no special authority
either: it is an ordinary plugin, hot-swappable while the loop runs.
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


class Judge(Plugin):
    """Grades cognition.proposal into cognition.verdict; approves nothing hollow."""

    def __init__(self) -> None:
        super().__init__(
            name="judge",
            requires={"workspace"},
            events_published={"cognition.verdict"},
            config_schema={
                "min_confidence": ConfigField(float, 0.05, "floor below which claims are noise"),
                "confidence_slack": ConfigField(
                    float, 1e-6, "tolerance when comparing claimed vs evidence confidence"
                ),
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
        # Tier 0 — well-formed and novel.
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
            return "REJECT", ["duplicate: already known"]
        if claimed < self.config("min_confidence"):
            return "REJECT", [f"confidence {claimed} below floor"]

        # Tier 1 — grounded: endpoints and every cited edge must exist.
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

        # Tier 2 — coherent: the evidence must actually carry the claim.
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

        return "AGREE", [f"grounded in {len(evidence)} edges, support {supported:.6f}"]
