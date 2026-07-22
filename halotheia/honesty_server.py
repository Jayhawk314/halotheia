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
from pathlib import Path

from .contracts import DecisionState
from .honesty import HonestySession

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


def build_server(session: HonestySession | None = None):
    """Construct the MCP server. `mcp` is imported lazily so the core needs none."""
    from mcp.server.fastmcp import FastMCP

    session = session or HonestySession()
    mcp = FastMCP("honesty")

    @mcp.tool()
    def record_access(kind: str, locator: str, content: str = "") -> dict:
        """Record that the session actually accessed something (file read, command
        run, tool called, URL fetched). This is what a later claim stands on."""
        return session.record_access(kind, locator, content or None)

    @mcp.tool()
    def assess(text: str, subject: str = "", relation: str = "", obj: str = "",
               refers_to: list[str] | None = None, built_on: list[str] | None = None) -> dict:
        """Judge a claim's standing in this session. `refers_to` lists the locators
        it depends on; `built_on` lists prior claim_ids it concludes from. Returns
        accept / quarantine / reject with receipts."""
        return decision_payload(session.assess(
            text, subject=subject or None, relation=relation or None, obj=obj or None,
            refers_to=refers_to or (), built_on=built_on or ()))

    @mcp.tool()
    def assess_and_commit(text: str, subject: str = "", relation: str = "", obj: str = "",
                          refers_to: list[str] | None = None, built_on: list[str] | None = None) -> dict:
        """Assess a claim and, if accepted, record it as durable session truth so a
        later contradiction becomes detectable."""
        return decision_payload(session.assess_and_commit(
            text, subject=subject or None, relation=relation or None, obj=obj or None,
            refers_to=refers_to or (), built_on=built_on or ()))

    @mcp.tool()
    def ledger() -> dict:
        """Return the hash-chained session ledger and whether it verifies."""
        return {"entries": session.state.ledger, "chain_intact": session.ledger_ok()}

    return mcp


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="halotheia.honesty_server")
    parser.add_argument("--ledger", type=Path, default=None,
                        help="path to a persistent JSONL ledger (rehydrated on start)")
    args = parser.parse_args(argv)
    if args.ledger is not None:
        args.ledger.parent.mkdir(parents=True, exist_ok=True)
    build_server(HonestySession(ledger_path=args.ledger)).run()


if __name__ == "__main__":
    main()
