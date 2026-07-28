# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""Claude conjecturer — the LLM organ: one proposal source among several.

Batches ``cognition.gap`` events and, on a self-rescheduling hook, asks Claude
for edge proposals (structured JSON via ``output_config.format``). Every
proposal it emits goes through the same judge as every other conjecture — the
LLM here is a creative organ, never an authority. Its survival rate shows up
in memory's per-proposer report.

Degrades gracefully: if the ``anthropic`` SDK is missing or no credentials
resolve (``ANTHROPIC_API_KEY``, ``ANTHROPIC_AUTH_TOKEN``, or an ``ant auth
login`` profile), the plugin stays dormant and the deterministic composer
keeps the loop alive. After ``max_failures`` API errors it goes dormant too.

Uses ``claude-fable-5`` with a server-side fallback to ``claude-opus-4-8``
(beta ``server-side-fallback-2026-06-01``) so a safety-classifier refusal
still yields an answer.
"""

from __future__ import annotations

import json
import logging
from typing import TYPE_CHECKING, Any

from uxok import ConfigField, Plugin, event

if TYPE_CHECKING:
    from uxok.protocols import Event as EventType

logger = logging.getLogger(__name__)

_PROPOSAL_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "proposals": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "source": {"type": "string"},
                    "target": {"type": "string"},
                    "relation": {"type": "string"},
                    "confidence": {"type": "number"},
                    "rationale": {"type": "string"},
                    "evidence": {
                        "type": "array",
                        "items": {
                            "type": "array",
                            "items": {"type": "string"},
                        },
                    },
                },
                "required": [
                    "source",
                    "target",
                    "relation",
                    "confidence",
                    "rationale",
                    "evidence",
                ],
                "additionalProperties": False,
            },
        }
    },
    "required": ["proposals"],
    "additionalProperties": False,
}

_SYSTEM = """You are a conjecture organ inside a knowledge-graph cognition loop.
You receive gaps (implied-but-missing edges) plus the local graph context. Propose
direct edges that close the gaps.

Rules — your proposals are judged by a symbolic gate that verifies every claim:
- Cite evidence: each proposal's `evidence` is a list of [source, target, relation]
  triples that MUST be edges present in the provided context, forming a chain from
  your proposal's source to its target under the same relation.
- Never claim more confidence than your evidence carries: set `confidence` to at
  most the product of the cited edges' confidences.
- Propose only edges absent from the context. No self-loops.
Ungrounded or overconfident proposals are killed as ORPHAN/HOLLOW and count
against your survival rate."""


class ClaudeConjecturer(Plugin):
    """Asks Claude to close gaps; the judge decides what survives."""

    def __init__(self) -> None:
        super().__init__(
            name="claude_conjecturer",
            requires={"workspace"},
            events_published={"cognition.proposal"},
            config_schema={
                "model": ConfigField(str, "claude-fable-5", "Anthropic model id"),
                "fallback_model": ConfigField(
                    str, "claude-opus-4-8", "server-side fallback on refusal ('' = none)"
                ),
                "flush_seconds": ConfigField(float, 2.0, "gap batch window, in seconds"),
                "max_gaps_per_call": ConfigField(int, 12, "gaps per API call"),
                "max_failures": ConfigField(int, 3, "API errors before going dormant"),
            },
        )
        self._client: Any = None
        self._pending: list[dict] = []
        self._failures = 0

    async def on_start(self) -> None:
        self._workspace = await self.get_capability("workspace")
        try:
            import anthropic
        except ImportError:
            logger.info("claude_conjecturer: anthropic SDK not installed — dormant")
            return
        try:
            # Zero-arg: resolves ANTHROPIC_API_KEY / ANTHROPIC_AUTH_TOKEN / ant profile.
            self._client = anthropic.AsyncAnthropic()
        except Exception as exc:  # noqa: BLE001 — no credentials of any kind
            logger.info("claude_conjecturer: no credentials (%s) — dormant", exc)
            return
        self._interval = max(1, int(self.config("flush_seconds") * self.core.config.tick_rate))
        await self.register_hook("claude_conjecturer.flush", self._flush)
        self.hook("claude_conjecturer.flush", at_tick=self.core.tick + self._interval)
        logger.info("claude_conjecturer: active with model %s", self.config("model"))

    @event("cognition.gap")
    async def _on_gap(self, ev: EventType) -> None:
        if self._client is not None:
            self._pending.append(ev.data)

    async def _flush(self) -> None:
        if self._client is None:
            return  # went dormant after repeated failures
        batch, self._pending = (
            self._pending[: self.config("max_gaps_per_call")],
            self._pending[self.config("max_gaps_per_call") :],
        )
        if batch:
            await self.create_background_task(self._conjecture(batch), name="claude-conjecture")
        self.hook("claude_conjecturer.flush", at_tick=self.core.tick + self._interval)

    def _context_for(self, batch: list[dict]) -> str:
        nodes = {g["source"] for g in batch} | {g["target"] for g in batch}
        nodes |= {g["via"] for g in batch if "via" in g}
        lines = [
            f"[{e.source!r}, {e.target!r}, {e.relation!r}] confidence={e.confidence}"
            for e in self._workspace.edges()
            if e.source in nodes or e.target in nodes
        ]
        return "\n".join(lines)

    async def _conjecture(self, batch: list[dict]) -> None:
        import anthropic

        prompt = (
            "Gaps observed (implied but missing edges):\n"
            + json.dumps(batch, indent=1)
            + "\n\nLocal graph context (existing edges you may cite as evidence):\n"
            + self._context_for(batch)
            + "\n\nPropose direct edges that close these gaps."
        )
        kwargs: dict[str, Any] = {
            "model": self.config("model"),
            "max_tokens": 4096,
            "system": _SYSTEM,
            "messages": [{"role": "user", "content": prompt}],
            "output_config": {"format": {"type": "json_schema", "schema": _PROPOSAL_SCHEMA}},
        }
        if self.config("fallback_model"):
            kwargs["betas"] = ["server-side-fallback-2026-06-01"]
            kwargs["fallbacks"] = [{"model": self.config("fallback_model")}]
        try:
            if "betas" in kwargs:
                response = await self._client.beta.messages.create(**kwargs)
            else:
                response = await self._client.messages.create(**kwargs)
        except anthropic.APIError as exc:
            self._failures += 1
            logger.warning("claude_conjecturer: API error %d: %s", self._failures, exc)
            if self._failures >= self.config("max_failures"):
                logger.warning("claude_conjecturer: too many failures — going dormant")
                self._client = None
            return
        if response.stop_reason == "refusal":
            logger.warning("claude_conjecturer: request refused — skipping batch")
            return
        text = next((b.text for b in response.content if b.type == "text"), "")
        try:
            proposals = json.loads(text)["proposals"]
        except (json.JSONDecodeError, KeyError, TypeError):
            logger.warning("claude_conjecturer: unparseable response — skipping batch")
            return
        for p in proposals:
            await self.emit(
                "cognition.proposal",
                {
                    "source": p["source"],
                    "target": p["target"],
                    "relation": p["relation"],
                    "confidence": p["confidence"],
                    "proposer": "claude",
                    "rationale": p["rationale"],
                    "evidence": [list(e) for e in p["evidence"]],
                },
            )
