# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""The slip-on surface (P1): aletheia as an MCP server. GRAMMAR.md sections 4-6, 9.

Two halves, deliberately separable:

* ``Session`` — the stdlib-only core. One session ledger plus the P1 operations as
  plain dict-returning methods: record_access, claim, user_input, verdict, compose,
  receipt, commit, retract, status. Refusals come back as data (``{"ok": False,
  "refusal": ...}``), never as a crashed tool — the agent must be able to read its
  own rejection.
* ``wrap_module()`` — the integration piece. Given another MCP tools module (first
  target: noesi-cpa's ``noesis.mcp.tools``), it re-exposes every public function
  with one change: each call is recorded as a ``tool_call`` access event *by the
  wrapper, not by the agent's discipline*, and the result comes back carrying the
  evidence handle needed to cite it. Narration like "I ran the closure engine" is
  then judgeable against what was actually called — the origin-story gap, closed
  for tool calls the same way it was closed for file reads.

The MCP layer itself needs the optional ``mcp`` package (the core does not):

    python -m aletheia.mcp_server --ledger session.jsonl \
        --wrap noesis.mcp.tools --chdir C:/Users/JAMES/github/noesi-cpa

Register for a noesi-cpa Claude Code session:

    claude mcp add aletheia -- <noesi-cpa venv python> -m aletheia.mcp_server ...
"""

from __future__ import annotations

import functools
import inspect
import json
from pathlib import Path

from .claims import Claim, new_claim
from .evidence import ARTIFACT_KINDS, Evidence, hash_content
from .judge import Verdict, judge_and_record
from .algebra import compose as compose_premises
from .ledger import Ledger
from . import receipts

USER_KINDS = ("assumption", "constraint", "question", "preference", "assertion")


def _canonical(result) -> str:
    return json.dumps(result, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False, default=str)


class Session:
    """One live session: a ledger plus the operations the MCP tools expose."""

    def __init__(self, ledger_path: str | Path):
        self.ledger = Ledger(ledger_path)

    # -- recording ---------------------------------------------------------

    def record_access(self, kind: str, locator: str, content: str = "",
                      content_hash: str = "") -> dict:
        """Record that an artifact was actually opened/run. Pass ``content`` to have
        the hash taken here, or a precomputed ``content_hash``, or neither."""
        try:
            h = content_hash or (hash_content(content) if content else None)
            event_id = self.ledger.record_access(kind, locator, content_hash=h)
            return {"ok": True, "access_event_id": event_id, "kind": kind,
                    "locator": locator, "content_hash": h}
        except ValueError as exc:
            return {"ok": False, "refusal": str(exc)}

    def claim(self, text: str, subject: str = "", relation: str = "", obj: str = "",
              confidence_word: str = "unstated", evidence: list[dict] | None = None,
              parents: list[str] | None = None, speaker: str = "model",
              kind: str = "assertion") -> dict:
        """Record a typed claim. Recording proves nothing — judging is separate."""
        try:
            c = new_claim(
                speaker, text, kind=kind,
                subject=subject or None, relation=relation or None, obj=obj or None,
                confidence_word=confidence_word,
                evidence=tuple(Evidence.from_dict(e) for e in (evidence or [])),
                parents=tuple(parents or []),
            )
            self.ledger.record_claim(c)
            return {"ok": True, "claim_id": c.id, "kind": c.kind, "speaker": c.speaker,
                    "confidence_value": c.confidence_value}
        except (ValueError, KeyError) as exc:
            return {"ok": False, "refusal": str(exc)}

    def user_input(self, text: str, kind: str = "assumption", subject: str = "",
                   relation: str = "", obj: str = "",
                   confidence_word: str = "unstated") -> dict:
        """Type the user's utterance. Both black boxes get clarity, not just one."""
        if kind not in USER_KINDS:
            return {"ok": False,
                    "refusal": f"user input kind must be one of {USER_KINDS}, got {kind!r}"}
        return self.claim(text, subject=subject, relation=relation, obj=obj,
                          confidence_word=confidence_word, speaker="user", kind=kind)

    # -- judging and composing --------------------------------------------

    def verdict(self, claim_id: str) -> dict:
        """Judge a recorded assertion. Deterministic; the verdict is recorded too."""
        c = self.ledger.claims().get(claim_id)
        if c is None:
            return {"ok": False, "refusal": f"no claim {claim_id!r} in this session"}
        try:
            v = judge_and_record(c, self.ledger)
        except ValueError as exc:
            return {"ok": False, "refusal": str(exc)}
        return {"ok": True, "verdict_id": v.id, "claim_id": claim_id,
                "status": v.status, "rule": v.rule, "reason": v.reason,
                "tier": v.tier, "checked": list(v.checked), "plain": v.plain()}

    def _verdict_obj(self, claim_id: str) -> Verdict | None:
        """Rebuild a Verdict from its recorded event (the fields compose() reads)."""
        e = self.ledger.verdict_for(claim_id)
        if e is None:
            return None
        return Verdict(id=e["id"], claim_id=e["claim_id"], status=e["status"],
                       rule=e["rule"], reason=e["reason"],
                       tier=e.get("tier", "unjudged"),
                       checked=tuple(e["checked"]), timestamp=e["ts"])

    def compose(self, claim_ids: list[str], conclusion_text: str = "") -> dict:
        """Compose recorded premises. Assertions must already be judged; the quantale
        decays confidence and any annihilator premise zeroes the composite."""
        premises: list[tuple[Claim, Verdict | None]] = []
        for cid in claim_ids:
            c = self.ledger.claims().get(cid)
            if c is None:
                return {"ok": False, "refusal": f"no claim {cid!r} in this session"}
            premises.append((c, self._verdict_obj(cid)))
        try:
            comp = compose_premises(premises, conclusion_text=conclusion_text)
        except ValueError as exc:
            return {"ok": False, "refusal": str(exc)}
        return {"ok": True, "status": comp.status, "confidence": comp.confidence,
                "tier": comp.tier, "premise_ids": list(comp.premise_ids),
                "weakest_ids": list(comp.weakest_ids),
                "assumption_ids": list(comp.assumption_ids),
                "receipt": list(comp.receipt), "plain": comp.plain()}

    # -- receipts, the door, retraction ------------------------------------

    def receipt(self, claim_id: str) -> dict:
        """The openable record: structured fields plus the plain-language rendering."""
        r = receipts.build(claim_id, self.ledger)
        r["plain"] = receipts.plain(r)
        return r

    def commit(self, claim_id: str) -> dict:
        """The one door. Requires a recorded AGREE verdict that reproduces."""
        try:
            event_id = self.ledger.commit(claim_id)
            return {"ok": True, "commit_event_id": event_id, "claim_id": claim_id}
        except ValueError as exc:
            return {"ok": False, "refusal": str(exc)}

    def retract(self, claim_id: str) -> dict:
        """Retract a claim: it expires and can never commit. Corrections are new claims."""
        if claim_id not in self.ledger.claims():
            return {"ok": False, "refusal": f"no claim {claim_id!r} in this session"}
        self.ledger.expire([claim_id], reason="retracted_by_speaker")
        return {"ok": True, "claim_id": claim_id, "expired": True}

    def status(self) -> dict:
        """Where this session stands, derived entirely from the ledger."""
        claims = self.ledger.claims()
        judged = [cid for cid in claims if self.ledger.verdict_for(cid)]
        return {"ledger": str(self.ledger.path),
                "chain_head": self.ledger.chain_head(),
                "claims": len(claims), "judged": len(judged),
                "committed": len(self.ledger.committed()),
                "expired": sum(1 for cid in claims if self.ledger.is_expired(cid)),
                "artifact_kinds": list(ARTIFACT_KINDS)}


def wrap_module(module, session: Session) -> dict[str, object]:
    """Wrap every public function of a tools module so each call auto-records a
    ``tool_call`` access event and returns its result with the evidence handle
    attached. The locator is ``<module>:<function>`` — cite it verbatim."""
    wrapped: dict[str, object] = {}
    for name, fn in inspect.getmembers(module, inspect.isfunction):
        if name.startswith("_") or fn.__module__ != module.__name__:
            continue
        locator = f"{module.__name__}:{name}"

        def make(fn=fn, locator=locator):
            @functools.wraps(fn)
            def call(*args, **kwargs):
                result = fn(*args, **kwargs)
                h = hash_content(_canonical(result))
                event_id = session.ledger.record_access("tool_call", locator,
                                                        content_hash=h)
                return {"result": result,
                        "aletheia_evidence": {"kind": "tool_call", "locator": locator,
                                              "content_hash": h,
                                              "access_event_id": event_id}}
            return call

        wrapped[name] = make()
    return wrapped


def main(argv: list[str] | None = None) -> None:
    import argparse
    import importlib
    import os

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ledger", default="aletheia_session.jsonl",
                        help="session ledger path (replayed if it exists)")
    parser.add_argument("--wrap", action="append", default=[],
                        help="tools module to wrap, e.g. noesis.mcp.tools (repeatable)")
    parser.add_argument("--chdir", default="",
                        help="working directory for wrapped modules' relative paths")
    args = parser.parse_args(argv)

    if args.chdir:
        os.chdir(args.chdir)

    try:
        from mcp.server.fastmcp import FastMCP
    except ImportError as exc:  # pragma: no cover — optional dependency
        raise SystemExit(
            "the MCP server needs the 'mcp' package (the aletheia core does not): "
            f"pip install mcp\n(import error: {exc})"
        )

    session = Session(args.ledger)
    mcp = FastMCP("aletheia")

    mcp.tool()(session.record_access)
    mcp.tool()(session.claim)
    mcp.tool()(session.user_input)
    mcp.tool()(session.verdict)
    mcp.tool()(session.compose)
    mcp.tool()(session.receipt)
    mcp.tool()(session.commit)
    mcp.tool()(session.retract)
    mcp.tool()(session.status)

    for module_name in args.wrap:
        module = importlib.import_module(module_name)
        for name, fn in wrap_module(module, session).items():
            mcp.tool(name=name)(fn)

    mcp.run()


if __name__ == "__main__":
    main()
