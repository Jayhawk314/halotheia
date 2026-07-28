# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""The honesty layer as a runnable MCP server (stdio).

Gives any LLM four tools: record what it actually accessed, then judge any claim
it makes against that record — grounded, hollow, or in conflict — with a
tamper-evident, optionally persistent ledger. The gate is deterministic; it
never asks another model.

Run:
    pip install mcp
    python -m halotheia.honesty_server --ledger sessions/honesty.jsonl

Register in Claude Code:
    claude mcp add honesty -- python -m halotheia.honesty_server \
        --ledger <abs path>/sessions/honesty.jsonl

The honesty core (`halotheia.honesty`) is pure stdlib and fully tested without
this file; only the transport needs `mcp`.
"""

from __future__ import annotations

import argparse
import functools
import importlib
import inspect
from pathlib import Path
from typing import Any, Callable

from .contracts import DecisionState
from .honesty import HonestySession

# Argument names that name a natural resource, and the locator scheme they map to.
# A wrapped read_file(path="a.py") then records access to `file://a.py`, so a
# later claim that refers to `file://a.py` grounds with no cooperation from the
# model — honest by construction, not by the model choosing to call record_access.
_LOCATOR_PARAMS: dict[str, str | None] = {
    "path": "file", "file": "file", "filename": "file", "filepath": "file",
    "url": "url", "uri": "url", "locator": None,
}


def locator_for(name: str, kwargs: dict[str, Any]) -> str:
    for param, scheme in _LOCATOR_PARAMS.items():
        value = kwargs.get(param)
        if value:
            return f"{scheme}://{value}" if scheme else str(value)
    return f"tool://{name}"


def recording_wrapper(fn: Callable, session: HonestySession) -> Callable:
    """Wrap one tool so calling it emits an access event by the wrapper itself,
    keyed by a natural locator, then returns the real result. The access record
    is created whether or not the model ever thinks to record it."""
    @functools.wraps(fn)
    def wrapped(**kwargs):
        result = fn(**kwargs)
        session.record_access("tool_call", locator_for(fn.__name__, kwargs), content=str(result))
        return result
    return wrapped

_STANDING = {
    DecisionState.ACCEPT: "grounded — a real access event backs this",
    DecisionState.QUARANTINE: "not established — nothing in this session backs it (needs review)",
    DecisionState.REJECT: "conflict — contradicts an already-committed claim",
}


def decision_payload(decision) -> dict:
    return {
        "state": decision.state.value,               # accept | quarantine | reject
        "standing": _STANDING[decision.state],
        "reasons": list(decision.reasons),
        "receipts": [
            {"engine": r.engine, "capability": r.capability.value, "verdict": r.native_verdict,
             "stance": r.stance.value, "witness": r.witness}
            for r in decision.receipts
        ],
        "claim_id": decision.claim.id,
    }


def build_server(session: HonestySession | None = None, wrap: str | None = None):
    """Construct the MCP server. `mcp` is imported lazily so the core needs none.

    ``wrap`` is a dotted module path whose public functions are re-served as
    auto-recording tools (the honest-by-construction path)."""
    from mcp.server.fastmcp import FastMCP

    session = session or HonestySession()
    mcp = FastMCP("honesty")
    if wrap:
        wrap_module(mcp, session, importlib.import_module(wrap))

    @mcp.tool()
    def record_access(kind: str, locator: str, content: str = "") -> dict:
        """Record that the session actually accessed something (file read, command
        run, tool called, URL fetched). This is what a later claim stands on."""
        return session.record_access(kind, locator, content or None)

    @mcp.tool()
    def assess(text: str, subject: str = "", relation: str = "", obj: str = "",
               refers_to: list[str] | None = None, built_on: list[str] | None = None,
               proposer: str = "unknown", tags: list[str] | None = None) -> dict:
        """Judge a claim's standing in this session. `refers_to` lists the locators
        it depends on; `built_on` lists prior claim_ids it concludes from.
        `proposer`/`tags` label the claim for the track record. Returns
        accept / quarantine / reject with receipts."""
        return decision_payload(session.assess(
            text, subject=subject or None, relation=relation or None, obj=obj or None,
            refers_to=refers_to or (), built_on=built_on or (), proposer=proposer, tags=tags or ()))

    @mcp.tool()
    def assess_and_commit(text: str, subject: str = "", relation: str = "", obj: str = "",
                          refers_to: list[str] | None = None, built_on: list[str] | None = None,
                          proposer: str = "unknown", tags: list[str] | None = None) -> dict:
        """Assess a claim and, if accepted, record it as durable session truth so a
        later contradiction becomes detectable."""
        return decision_payload(session.assess_and_commit(
            text, subject=subject or None, relation=relation or None, obj=obj or None,
            refers_to=refers_to or (), built_on=built_on or (), proposer=proposer, tags=tags or ()))

    @mcp.tool()
    def ledger() -> dict:
        """Return the hash-chained session ledger and whether it verifies."""
        return {"entries": session.state.ledger, "chain_intact": session.ledger_ok()}

    return mcp


def wrap_module(mcp, session: HonestySession, module) -> list[str]:
    """Register every public function of a tools module as an auto-recording
    tool on the server. A model that does its work *through* these tools cannot
    later claim about something it never actually fetched — the wrapper recorded
    exactly what was touched."""
    names: list[str] = []
    exported = getattr(module, "TOOLS", None)
    functions = list(exported) if exported else [
        fn for name, fn in inspect.getmembers(module, inspect.isfunction)
        if not name.startswith("_") and fn.__module__ == module.__name__
    ]
    for fn in functions:
        mcp.tool(name=fn.__name__)(recording_wrapper(fn, session))
        names.append(fn.__name__)
    return names


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="halotheia.honesty_server")
    parser.add_argument("--ledger", type=Path, default=None,
                        help="path to a persistent JSONL ledger (rehydrated on start)")
    parser.add_argument("--wrap", default=None,
                        help="dotted module path whose tools are re-served as auto-recording")
    args = parser.parse_args(argv)
    if args.ledger is not None:
        args.ledger.parent.mkdir(parents=True, exist_ok=True)
    build_server(HonestySession(ledger_path=args.ledger), wrap=args.wrap).run()


if __name__ == "__main__":
    main()
