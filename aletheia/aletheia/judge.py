# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""THE DETERMINISTIC GATE. Pure functions: no LLM, no network, no randomness.

Verdict vocabulary and decision structure ported from KOMPOSOS-V cog/schema.py
(VerificationStatus) and cog/engine.py (check_claim), stripped of the Category machinery.
Rules fire in strict precedence order (GRAMMAR.md section 6); the first that applies wins,
and the receipt names the rule.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime, timezone

from .claims import Claim
from .coherence import values_agree
from .evidence import ARTIFACT_KINDS

AGREE = "agree"
ORPHAN = "orphan"
HOLLOW = "hollow"
REJECT = "reject"
NOT_ASSESSED = "not_assessed"

STATUSES = (AGREE, HOLLOW, ORPHAN, NOT_ASSESSED, REJECT)

@dataclass(frozen=True)
class Verdict:
    id: str
    claim_id: str
    status: str
    rule: str
    reason: str
    tier: str
    checked: tuple[dict, ...]
    timestamp: str

    def plain(self) -> str:
        """Plain language first (GRAMMAR.md section 9); the vocabulary is one click down."""
        if self.status == AGREE:
            n = sum(1 for c in self.checked if c.get("resolved"))
            return f"Verified — backed by {n} receipt(s) from this session."
        if self.status == NOT_ASSESSED:
            bad = next((c for c in self.checked
                        if c["kind"] in ARTIFACT_KINDS and not c.get("resolved")), None)
            loc = repr(bad["locator"]) if bad else "an artifact"
            if bad and "stale" in bad.get("why", ""):
                return (f"Not assessed — {loc} was accessed, but the content cited "
                        "does not match what was actually seen (stale or misquoted).")
            return (f"Not assessed — refers to {loc}, "
                    "which was never opened or run in this session.")
        if self.status == REJECT:
            return f"Contradicted — conflicts with an already-committed claim: {self.reason}."
        if self.status == HOLLOW:
            return ("Hollow — connected to things we know, but nothing was actually "
                    "checked. No receipt exists.")
        return ("Ungrounded — no evidence and no connection to anything established "
                "this session.")


def _norm(s: str | None) -> str | None:
    return s.strip().lower() if isinstance(s, str) else None


def _verdict(claim: Claim, status: str, rule: str, reason: str, tier: str,
             checked: list[dict]) -> Verdict:
    return Verdict(
        id=f"vd-{uuid.uuid4().hex[:12]}",
        claim_id=claim.id,
        status=status,
        rule=rule,
        reason=reason,
        tier=tier,
        checked=tuple(checked),
        timestamp=datetime.now(timezone.utc).isoformat(),
    )


def _check_evidence(claim: Claim, ledger) -> list[dict]:
    """Resolve every evidence pointer individually (GRAMMAR.md section 4)."""
    checked: list[dict] = []
    committed = ledger.committed()
    for ev in claim.evidence:
        entry = {"kind": ev.kind, "locator": ev.locator, "resolved": False, "why": ""}
        if ev.kind in ARTIFACT_KINDS:
            access = ledger.find_access(ev.kind, ev.locator)
            if access is None:
                entry["why"] = "no access event in this session"
            elif (ev.content_hash and access.get("content_hash")
                  and ev.content_hash != access["content_hash"]):
                entry["why"] = "stale: content hash does not match what was accessed"
            else:
                entry["resolved"] = True
                entry["why"] = f"access event {access['id']}"
                entry["access_event_id"] = access["id"]
        else:  # committed_claim
            if ev.locator in committed:
                entry["resolved"] = True
                entry["why"] = "referenced claim is committed"
            else:
                entry["why"] = "referenced claim is not in committed memory"
        checked.append(entry)
    return checked


def _connected(claim: Claim, ledger) -> str | None:
    """A reason string if the claim touches committed memory, else None."""
    committed = ledger.committed()
    for pid in claim.parents:
        if pid in committed:
            return f"parent {pid} is committed"
    subj, obj = _norm(claim.subject), _norm(claim.obj)
    for c in committed.values():
        for mine, theirs in ((subj, _norm(c.subject)), (subj, _norm(c.obj)),
                             (obj, _norm(c.subject)), (obj, _norm(c.obj))):
            if mine is not None and mine == theirs:
                return f"shares {mine!r} with committed claim {c.id}"
    return None


def judge(claim: Claim, ledger) -> Verdict:
    """Judge one assertion against the session ledger. Deterministic and reproducible:
    the same claim and ledger state always yield the same status (commit() relies on this).
    """
    if claim.kind != "assertion":
        raise ValueError(
            f"only assertions are judged; {claim.id} is a {claim.kind!r} (standing: declared)"
        )

    checked = _check_evidence(claim, ledger)

    # Rule 1 — REJECT: contradicts committed memory on the same (subject, relation).
    if claim.subject is not None and claim.relation is not None and claim.obj is not None:
        for c in ledger.committed().values():
            if (_norm(c.subject) == _norm(claim.subject)
                    and _norm(c.relation) == _norm(claim.relation)
                    and c.obj is not None
                    and not values_agree(claim.obj, c.obj)):
                return _verdict(
                    claim, REJECT, "contradicts_committed",
                    f"object {claim.obj!r} disagrees with committed claim {c.id} "
                    f"({c.obj!r}) on ('{claim.subject}', '{claim.relation}')",
                    "unjudged", checked)

    # Rule 2 — NOT_ASSESSED: any artifact reference without a matching access event
    # (including stale hashes). One unread citation poisons the whole claim.
    unaccessed = [c for c in checked
                  if c["kind"] in ARTIFACT_KINDS and not c["resolved"]]
    if unaccessed:
        first = unaccessed[0]
        return _verdict(
            claim, NOT_ASSESSED, "unaccessed_reference",
            f"{first['kind']} '{first['locator']}': {first['why']}",
            "not_assessed", checked)

    # Rule 3 — AGREE: at least one evidence pointer resolves.
    resolved = [c for c in checked if c["resolved"]]
    if resolved:
        via_artifact = any(c["kind"] in ARTIFACT_KINDS for c in resolved)
        tier = "measured" if via_artifact else "derived"
        return _verdict(
            claim, AGREE, "evidence_resolves",
            f"{len(resolved)} of {len(checked)} evidence pointer(s) resolve",
            tier, checked)

    # Rule 4 — HOLLOW: no evidence, but connected to committed memory. The flagship:
    # well-formed, fluent, connected — and nothing was actually checked.
    if not claim.evidence:
        connection = _connected(claim, ledger)
        if connection:
            return _verdict(
                claim, HOLLOW, "connected_but_receipt_free",
                f"no evidence offered; {connection}",
                claim.tier if claim.tier in ("screening", "simulated") else "unjudged",
                checked)

    # Rule 5 — ORPHAN: nothing connects this to the session at all.
    return _verdict(
        claim, ORPHAN, "no_ground_no_connection",
        "no resolvable evidence and no connection to committed memory",
        claim.tier if claim.tier in ("screening", "simulated") else "unjudged",
        checked)


def judge_and_record(claim: Claim, ledger) -> Verdict:
    """Convenience: judge, then record the verdict in the ledger."""
    verdict = judge(claim, ledger)
    ledger.record_verdict(verdict)
    return verdict
