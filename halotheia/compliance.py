# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""Continuous compliance evidence — the tamper-evident ledger, as a sellable artifact.

Every decision the court seals into a hash-chained ledger is compliance evidence:
a defensible record of *what was checked, what the verdict was, and that the record
has not been altered*. This module turns a raw ledger into an auditor-ready
package — a control-by-control summary, the observation (access) log that grounds
it, and a cryptographic integrity attestation.

This is the "expand" revenue motion from PRODUCT_AGENT_FIREWALL.md: the same
ledger the agent firewall produces, packaged for the GRC / audit budget. It reads
any ledger produced by ``halotheia.honesty`` / ``halotheia.firewall`` — the module
never mutates it.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Iterable, Mapping

from .contracts import digest

_ZERO = "0" * 64

# The court's decision states, in compliance language.
OUTCOME_LABEL = {
    "accept": "SATISFIED",       # a real receipt backs the claim
    "quarantine": "NEEDS_REVIEW",  # unverifiable — a human must look
    "reject": "FAILED",          # contradicted by evidence or prior commitment
}


@dataclass(frozen=True)
class ControlRecord:
    """One adjudicated claim, rendered as a compliance control result."""
    claim_id: str
    statement: str
    outcome: str          # SATISFIED / NEEDS_REVIEW / FAILED
    state: str            # raw court state (accept/quarantine/reject)
    verdicts: Mapping[str, str]
    reasons: tuple[str, ...]
    proposer: str


@dataclass(frozen=True)
class Observation:
    """One recorded access event — the evidence base decisions are grounded in."""
    kind: str
    locator: str
    content_hash: str | None


@dataclass
class EvidencePackage:
    controls: list[ControlRecord] = field(default_factory=list)
    observations: list[Observation] = field(default_factory=list)
    integrity_ok: bool = False
    entry_count: int = 0

    @classmethod
    def from_ledger(cls, ledger: Iterable[Mapping[str, Any]]) -> "EvidencePackage":
        entries = list(ledger)
        pkg = cls(integrity_ok=_verify_chain(entries), entry_count=len(entries))
        for entry in entries:
            kind = entry.get("type")
            if kind == "access":
                pkg.observations.append(Observation(
                    entry.get("kind", ""), entry["locator"], entry.get("content_hash")))
            elif kind == "assessment":
                state = entry["state"]
                pkg.controls.append(ControlRecord(
                    claim_id=entry["claim_id"],
                    statement=entry.get("text", ""),
                    outcome=OUTCOME_LABEL.get(state, state.upper()),
                    state=state,
                    verdicts=dict(entry.get("verdicts", {})),
                    reasons=tuple(entry.get("reasons", ())),
                    proposer=entry.get("proposer", "unknown"),
                ))
        return pkg

    @classmethod
    def from_session(cls, session: Any) -> "EvidencePackage":
        """Convenience: build from a HonestySession / AgentFirewall's session."""
        state = getattr(session, "session", session)  # accept a firewall too
        return cls.from_ledger(state.state.ledger)

    def summary(self) -> dict[str, Any]:
        counts: dict[str, int] = {"SATISFIED": 0, "NEEDS_REVIEW": 0, "FAILED": 0}
        for control in self.controls:
            counts[control.outcome] = counts.get(control.outcome, 0) + 1
        return {
            "controls_total": len(self.controls),
            "observations": len(self.observations),
            "outcomes": counts,
            "integrity_ok": self.integrity_ok,
            "entries": self.entry_count,
        }

    def render(self) -> str:
        s = self.summary()
        seal = "INTACT" if self.integrity_ok else "BROKEN - evidence has been altered"
        lines = [
            "COMPLIANCE EVIDENCE PACKAGE",
            "=" * 60,
            f"Tamper-evident chain: {seal}  ({s['entries']} sealed entries)",
            f"Controls adjudicated : {s['controls_total']}  "
            f"(SATISFIED {s['outcomes']['SATISFIED']}, "
            f"NEEDS_REVIEW {s['outcomes']['NEEDS_REVIEW']}, "
            f"FAILED {s['outcomes']['FAILED']})",
            f"Observations on file : {s['observations']}",
            "",
            "CONTROL RESULTS",
            "-" * 60,
        ]
        for c in self.controls:
            lines.append(f"[{c.outcome:<12}] {c.statement}")
            detail = "; ".join(f"{k}={v}" for k, v in c.verdicts.items())
            if detail:
                lines.append(f"               {detail}")
        lines += ["", "EVIDENCE BASE (recorded observations)", "-" * 60]
        for o in self.observations:
            h = (o.content_hash or "—")[:23]
            lines.append(f"  {o.kind:>6}  {o.locator}   {h}")
        return "\n".join(lines)


def _verify_chain(entries: list[Mapping[str, Any]]) -> bool:
    """Re-derive the hash chain; any tampering breaks it (mirrors ledger_ok)."""
    prev = _ZERO
    for entry in entries:
        body = {k: v for k, v in entry.items() if k != "entry_hash"}
        if body.get("prev_hash") != prev:
            return False
        if digest(body).split(":", 1)[1] != entry.get("entry_hash"):
            return False
        prev = entry["entry_hash"]
    return True
