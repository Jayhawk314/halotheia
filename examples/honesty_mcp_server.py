"""An MCP server that gives any LLM an honesty layer.

Slip it on and the model's session gains four tools. The model (or the harness
wrapping it) records what it actually accesses; then any claim it makes is
judged by the court — grounded, hollow, or in conflict — and every decision is a
tamper-evident receipt. The gate is deterministic; it never asks another model.

Run:
    pip install mcp
    python -m examples.honesty_mcp_server
    # register in Claude Code:
    claude mcp add honesty -- python -m examples.honesty_mcp_server

The honesty *core* (`halotheia.honesty`) is pure stdlib and fully tested without
this file; only the transport below needs `mcp`.
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from halotheia.contracts import DecisionState
from halotheia.honesty import HonestySession


def _decision_payload(decision) -> dict:
    return {
        "state": decision.state.value,               # accept | quarantine | reject
        "standing": {
            DecisionState.ACCEPT: "grounded — a real access event backs this",
            DecisionState.QUARANTINE: "not established — nothing in this session backs it (needs review)",
            DecisionState.REJECT: "conflict — contradicts an already-committed claim",
        }[decision.state],
        "reasons": list(decision.reasons),
        "receipts": [
            {"engine": r.engine, "capability": r.capability.value, "verdict": r.native_verdict,
             "stance": r.stance.value, "witness": r.witness}
            for r in decision.receipts
        ],
        "claim_id": decision.claim.id,
    }


def build_server(session: HonestySession | None = None):
    """Construct the MCP server. Imported lazily so the core needs no `mcp`."""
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
        """Judge a claim's standing in this session. `refers_to` lists the
        locators it depends on; `built_on` lists prior claim_ids it concludes
        from. Returns accept / quarantine / reject with receipts."""
        decision = session.assess(
            text, subject=subject or None, relation=relation or None, obj=obj or None,
            refers_to=refers_to or (), built_on=built_on or ())
        return _decision_payload(decision)

    @mcp.tool()
    def assess_and_commit(text: str, subject: str = "", relation: str = "", obj: str = "",
                          refers_to: list[str] | None = None, built_on: list[str] | None = None) -> dict:
        """Assess a claim and, if it is accepted, record it as durable session
        truth so a later contradiction becomes detectable."""
        decision = session.assess_and_commit(
            text, subject=subject or None, relation=relation or None, obj=obj or None,
            refers_to=refers_to or (), built_on=built_on or ())
        return _decision_payload(decision)

    @mcp.tool()
    def ledger() -> dict:
        """Return the hash-chained session ledger and whether it verifies."""
        return {"entries": session.state.ledger, "chain_intact": session.ledger_ok()}

    return mcp


def main() -> None:
    build_server().run()


if __name__ == "__main__":
    main()
