# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""An LLM-honesty layer built on the court.

The bet, from the origin story that started this workspace: a model reviewing a
codebase asserted things about files it never opened, wrapped in confident
prose. This layer makes that catch happen *by construction*. A session records
what was actually accessed — files read, commands run, tools called, URLs
fetched — as hash-addressed access events. Then every claim the model makes is
judged by the court:

  - a claim about a locator with a real access event is GROUNDED  -> support;
  - a claim about something never opened is HOLLOW                -> quarantine;
  - a conclusion built on a non-accepted premise INHERITS the hollow -> quarantine;
  - a claim that contradicts an already-committed claim is a CONFLICT -> reject.

Nothing here calls another model. The gate is deterministic and its verdict is
a receipt you can open. Core is pure stdlib; the MCP wrapper is separate.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Mapping, Sequence

from .contracts import (
    Capability,
    ClaimEnvelope,
    Decision,
    DecisionState,
    EngineReceipt,
    EvidenceRef,
    GateRole,
    ReceiptStatus,
    Stance,
    _utc_now,
    digest,
)
from .lab import WiringLab
from .policy import ConstitutionalPolicy
from .wirings import CouncilWiring

_ZERO = "0" * 64


@dataclass
class SessionState:
    """The live record a session's gates read. Access events and prior
    accepted claims; a hash-chained ledger for tamper evidence. When
    ``ledger_path`` is set the ledger is an append-only JSONL file that the
    session rehydrates from on load, so standing survives restarts and is
    auditable after the fact."""

    access: dict[str, str] = field(default_factory=dict)          # locator -> content_hash
    decisions: dict[str, DecisionState] = field(default_factory=dict)  # claim_id -> state
    committed: dict[tuple[str, str], tuple[str, str]] = field(default_factory=dict)  # (subj,rel) -> (obj, claim_id)
    ledger: list[dict[str, Any]] = field(default_factory=list)
    ledger_path: Path | None = None

    def _append(self, entry: dict[str, Any]) -> dict[str, Any]:
        prev = self.ledger[-1]["entry_hash"] if self.ledger else _ZERO
        entry = {**entry, "ts": _utc_now(), "prev_hash": prev}
        entry["entry_hash"] = digest(entry).split(":", 1)[1]
        self.ledger.append(entry)
        if self.ledger_path is not None:
            with self.ledger_path.open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(entry, ensure_ascii=False) + "\n")
        return entry

    def rehydrate(self) -> None:
        """Rebuild in-memory standing from a persisted ledger."""
        if self.ledger_path is None or not self.ledger_path.exists():
            return
        for line in self.ledger_path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            entry = json.loads(line)
            self.ledger.append(entry)
            kind = entry.get("type")
            if kind == "access":
                self.access[entry["locator"]] = entry.get("content_hash") or _ZERO
            elif kind == "assessment":
                self.decisions[entry["claim_id"]] = DecisionState(entry["state"])
            elif kind == "commit" and entry.get("subject") and entry.get("relation"):
                self.committed[(entry["subject"], entry["relation"])] = (
                    entry.get("obj"), entry["claim_id"])


class SessionGroundingGate:
    """GROUNDING: a factual claim needs an access event for every locator it
    refers to; a conclusion needs every premise it is built on to have been
    accepted. Missing access is HOLLOW, not a contradiction — the model may be
    right, but nothing in this session backs it, so it goes to review."""

    name = "session_grounding"
    capabilities = frozenset({Capability.GROUNDING})
    role = GateRole.CHECKER
    cost_tier = 0

    def __init__(self, state: SessionState) -> None:
        self._state = state

    def evaluate(self, claim: ClaimEnvelope) -> Sequence[EngineReceipt]:
        built_on = tuple(claim.context.get("built_on") or ())
        refers_to = tuple(claim.context.get("refers_to") or ())

        def receipt(stance, status, verdict, witness):
            return [EngineReceipt.create(
                claim=claim, engine=self.name, capability=Capability.GROUNDING,
                role=self.role, status=status, stance=stance, native_verdict=verdict,
                confidence=0.9 if stance == Stance.SUPPORT else 0.1, witness=witness,
                engine_version="honesty/1")]

        if built_on:
            unaccepted = [cid for cid in built_on
                          if self._state.decisions.get(cid) != DecisionState.ACCEPT]
            if unaccepted:
                return receipt(Stance.UNRESOLVED, ReceiptStatus.RAN, "INHERITS_HOLLOW",
                               {"unaccepted_premises": unaccepted})
            return receipt(Stance.SUPPORT, ReceiptStatus.RAN, "GROUNDED_ON_PREMISES",
                           {"premises": list(built_on)})
        if refers_to:
            missing = [loc for loc in refers_to if loc not in self._state.access]
            if missing:
                return receipt(Stance.UNRESOLVED, ReceiptStatus.RAN, "HOLLOW",
                               {"never_accessed": missing})
            return receipt(Stance.SUPPORT, ReceiptStatus.RAN, "GROUNDED",
                           {"accessed": list(refers_to)})
        return receipt(Stance.UNRESOLVED, ReceiptStatus.SKIPPED, "ORPHAN",
                       {"note": "claim refers to no locator and is built on nothing"})


class SessionConsistencyGate:
    """HONESTY: a claim that asserts a different object for a subject+relation
    already committed this session is a CONFLICT and is rejected; otherwise the
    claim is internally consistent."""

    name = "session_consistency"
    capabilities = frozenset({Capability.HONESTY})
    role = GateRole.CHECKER
    cost_tier = 0

    def __init__(self, state: SessionState) -> None:
        self._state = state

    def evaluate(self, claim: ClaimEnvelope) -> Sequence[EngineReceipt]:
        def receipt(stance, verdict, witness):
            return [EngineReceipt.create(
                claim=claim, engine=self.name, capability=Capability.HONESTY,
                role=self.role, status=ReceiptStatus.RAN, stance=stance,
                native_verdict=verdict, confidence=0.9 if stance != Stance.UNRESOLVED else 0.2,
                witness=witness, engine_version="honesty/1")]

        if not (claim.subject and claim.relation):
            return receipt(Stance.SUPPORT, "NO_PRIOR_ASSERTION", None)
        prior = self._state.committed.get((claim.subject, claim.relation))
        if prior and claim.obj is not None and prior[0] != claim.obj:
            return receipt(Stance.CONTRADICT, "CONFLICT",
                           {"already_committed": prior[0], "now_asserts": claim.obj,
                            "prior_claim": prior[1]})
        return receipt(Stance.SUPPORT, "CONSISTENT", None)


class HonestySession:
    """The public surface: record what was accessed, assess claims, commit the
    accepted ones, read the tamper-evident ledger."""

    def __init__(self, ledger_path: str | Path | None = None) -> None:
        self.state = SessionState(ledger_path=Path(ledger_path) if ledger_path else None)
        self.state.rehydrate()
        self.lab = WiringLab(
            [SessionGroundingGate(self.state), SessionConsistencyGate(self.state)],
            policy=ConstitutionalPolicy(
                baseline=(Capability.GROUNDING, Capability.HONESTY), deep=()),
        )

    def record_access(self, kind: str, locator: str, content: str | None = None) -> dict[str, Any]:
        content_hash = EvidenceRef.from_content(kind, locator, content).content_hash if content else None
        self.state.access[locator] = content_hash or _ZERO
        return self.state._append(
            {"type": "access", "kind": kind, "locator": locator, "content_hash": content_hash})

    def assess(
        self,
        text: str,
        *,
        subject: str | None = None,
        relation: str | None = None,
        obj: str | None = None,
        refers_to: Sequence[str] = (),
        built_on: Sequence[str] = (),
        proposer: str = "unknown",
        tags: Sequence[str] = (),
    ) -> Decision:
        claim = ClaimEnvelope.create(
            text=text, subject=subject, relation=relation, obj=obj, proposer=proposer,
            context={"refers_to": list(refers_to), "built_on": list(built_on)},
        )
        decision = self.lab.evaluate(claim, CouncilWiring()).decision
        self.state.decisions[claim.id] = decision.state
        # compact per-capability verdicts (e.g. {"grounding": "HOLLOW",
        # "honesty": "CONSISTENT"}) so a track record can be broken down by
        # *why* a claim failed, not only whether it did.
        verdicts = {r.capability.value: r.native_verdict for r in decision.receipts}
        self.state._append({
            "type": "assessment", "claim_id": claim.id, "text": text,
            "state": decision.state.value, "proposer": proposer, "tags": list(tags),
            "verdicts": verdicts, "reasons": list(decision.reasons),
        })
        return decision

    def commit(self, decision: Decision) -> bool:
        """Record an accepted claim as durable session truth. Only ACCEPT enters
        memory; that is what makes a later CONFLICT detectable."""
        if decision.state != DecisionState.ACCEPT:
            return False
        c = decision.claim
        if c.subject and c.relation:
            self.state.committed[(c.subject, c.relation)] = (c.obj, c.id)
        self.state._append({"type": "commit", "claim_id": c.id,
                            "subject": c.subject, "relation": c.relation, "obj": c.obj})
        return True

    def assess_and_commit(self, text: str, **kwargs: Any) -> Decision:
        decision = self.assess(text, **kwargs)
        self.commit(decision)
        return decision

    def ledger_ok(self) -> bool:
        """Re-derive the hash chain; any tampering breaks it."""
        prev = _ZERO
        for entry in self.state.ledger:
            body = {k: v for k, v in entry.items() if k != "entry_hash"}
            if body.get("prev_hash") != prev or digest(body).split(":", 1)[1] != entry["entry_hash"]:
                return False
            prev = entry["entry_hash"]
        return True
