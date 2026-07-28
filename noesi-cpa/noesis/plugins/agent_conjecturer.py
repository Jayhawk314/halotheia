# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""Agent conjecturer — Claude Code itself as an organ of the loop.

Spawns the local ``claude`` CLI in headless mode (``claude -p --output-format
json``) instead of calling the Messages API: it runs on the same claude.ai
subscription login the user's coding agent uses, so no API credits are needed.
``ANTHROPIC_API_KEY``/``ANTHROPIC_AUTH_TOKEN`` are stripped from the child
environment — headless mode prefers them over the subscription login, which is
usually not what a subscription user wants.

Same contract as every proposer: batch ``cognition.gap`` events, propose edges
with cited evidence, emit ``cognition.proposal`` (proposer ``claude_agent``),
and take whatever the judge decides. One subprocess in flight at a time — a
headless turn takes seconds, and stacking them would pile up duplicates the
judge just rejects anyway.

Dormant when the CLI is not on PATH; dormant after ``max_failures`` errors.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import shutil
from typing import TYPE_CHECKING

from uxok import ConfigField, Plugin, event

if TYPE_CHECKING:
    from uxok.protocols import Event as EventType

logger = logging.getLogger(__name__)

_RULES = """You are a conjecture organ inside a knowledge-graph cognition loop.
You receive gaps (implied-but-missing edges) plus the local graph context. Propose
direct edges that close the gaps.

Rules — your proposals are judged by a symbolic gate that verifies every claim:
- Cite evidence: each proposal's "evidence" is a list of [source, target, relation]
  triples that MUST be edges present in the provided context, forming a chain from
  your proposal's source to its target under the same relation.
- Never claim more confidence than your evidence carries: set "confidence" to at
  most the product of the cited edges' confidences.
- No self-loops. Ungrounded or overconfident proposals are killed as ORPHAN/HOLLOW.

Output ONLY a raw JSON object, no markdown fences, no prose, exactly this shape:
{"proposals": [{"source": str, "target": str, "relation": str, "confidence": number,
"rationale": str, "evidence": [[str, str, str], ...]}, ...]}"""


class AgentConjecturer(Plugin):
    """One headless Claude Code turn per gap batch; the judge decides what survives."""

    def __init__(self) -> None:
        super().__init__(
            name="agent_conjecturer",
            requires={"workspace"},
            events_published={"cognition.proposal"},
            config_schema={
                "command": ConfigField(str, "claude", "CLI executable name or path"),
                "model": ConfigField(str, "", "--model override ('' = CLI default)"),
                "flush_seconds": ConfigField(float, 5.0, "gap batch window, in seconds"),
                "max_gaps_per_call": ConfigField(int, 12, "gaps per CLI call"),
                "max_failures": ConfigField(int, 3, "errors before going dormant"),
                "timeout_seconds": ConfigField(float, 180.0, "kill the CLI call after this"),
                "prefer_subscription": ConfigField(
                    bool, True, "strip ANTHROPIC_API_KEY/AUTH_TOKEN so the claude.ai login is used"
                ),
            },
        )
        self._cli: str | None = None
        self._pending: list[dict] = []
        self._busy = False
        self._failures = 0

    async def on_start(self) -> None:
        self._workspace = await self.get_capability("workspace")
        self._cli = shutil.which(self.config("command"))
        if self._cli is None:
            logger.info("agent_conjecturer: %r not on PATH — dormant", self.config("command"))
            return
        self._interval = max(1, int(self.config("flush_seconds") * self.core.config.tick_rate))
        await self.register_hook("agent_conjecturer.flush", self._flush)
        self.hook("agent_conjecturer.flush", at_tick=self.core.tick + self._interval)
        logger.info("agent_conjecturer: active via %s", self._cli)

    @event("cognition.gap")
    async def _on_gap(self, ev: EventType) -> None:
        if self._cli is not None:
            self._pending.append(ev.data)

    async def _flush(self) -> None:
        if self._cli is None:
            return  # went dormant after repeated failures
        if self._pending and not self._busy:
            batch = self._pending[: self.config("max_gaps_per_call")]
            self._pending = self._pending[self.config("max_gaps_per_call") :]
            self._busy = True
            await self.create_background_task(self._conjecture(batch), name="agent-conjecture")
        self.hook("agent_conjecturer.flush", at_tick=self.core.tick + self._interval)

    def _context_for(self, batch: list[dict]) -> str:
        nodes = {g["source"] for g in batch} | {g["target"] for g in batch}
        nodes |= {g["via"] for g in batch if "via" in g}
        return "\n".join(
            f'["{e.source}", "{e.target}", "{e.relation}"] confidence={e.confidence}'
            for e in self._workspace.edges()
            if e.source in nodes or e.target in nodes
        )

    def _child_env(self) -> dict[str, str]:
        env = dict(os.environ)
        if self.config("prefer_subscription"):
            env.pop("ANTHROPIC_API_KEY", None)
            env.pop("ANTHROPIC_AUTH_TOKEN", None)
        return env

    async def _conjecture(self, batch: list[dict]) -> None:
        try:
            prompt = (
                _RULES
                + "\n\nGaps observed (implied but missing edges):\n"
                + json.dumps(batch, indent=1)
                + "\n\nLocal graph context (existing edges you may cite as evidence):\n"
                + self._context_for(batch)
                + "\n\nPropose direct edges that close these gaps. Raw JSON only."
            )
            command = f'"{self._cli}" -p --output-format json --max-turns 1'
            if self.config("model"):
                command += f' --model {self.config("model")}'
            proc = await asyncio.create_subprocess_shell(
                command,
                stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                env=self._child_env(),
            )
            try:
                stdout, stderr = await asyncio.wait_for(
                    proc.communicate(prompt.encode("utf-8")),
                    timeout=self.config("timeout_seconds"),
                )
            except TimeoutError:
                proc.kill()
                self._fail("timed out")
                return
            if proc.returncode != 0:
                self._fail(f"exit {proc.returncode}: {stderr.decode(errors='replace')[:200]}")
                return
            proposals = self._parse(stdout.decode("utf-8", errors="replace"))
            if proposals is None:
                self._fail("unparseable output")
                return
            self._failures = 0
            for p in proposals:
                await self.emit(
                    "cognition.proposal",
                    {
                        "source": p["source"],
                        "target": p["target"],
                        "relation": p["relation"],
                        "confidence": p["confidence"],
                        "proposer": "claude_agent",
                        "rationale": p.get("rationale", ""),
                        "evidence": [list(e) for e in p["evidence"]],
                    },
                )
        finally:
            self._busy = False

    def _parse(self, raw: str) -> list[dict] | None:
        """Outer CLI envelope -> .result text -> the proposals JSON inside it."""
        try:
            envelope = json.loads(raw.strip().splitlines()[-1])
        except (json.JSONDecodeError, IndexError):
            return None
        if envelope.get("is_error"):
            logger.warning("agent_conjecturer: CLI error: %s", envelope.get("result"))
            return None
        text = envelope.get("result", "")
        start, end = text.find("{"), text.rfind("}")
        if start < 0 or end <= start:
            return None
        try:
            proposals = json.loads(text[start : end + 1])["proposals"]
        except (json.JSONDecodeError, KeyError, TypeError):
            return None
        return proposals if isinstance(proposals, list) else None

    def _fail(self, reason: str) -> None:
        self._failures += 1
        logger.warning("agent_conjecturer: failure %d: %s", self._failures, reason)
        if self._failures >= self.config("max_failures"):
            logger.warning("agent_conjecturer: too many failures — going dormant")
            self._cli = None
