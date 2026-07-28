# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""Append-only JSONL session ledger, and the ONE DOOR into committed memory.

Schema: LEDGER_SPEC.md (v1). Everything — committed memory, expiry, access history —
is derived by replaying the file; a fresh process resumes a session by replay alone.

commit() is the only code path that writes committed state, and it re-runs the
deterministic judge before opening the door: a forged or stale verdict fails
reproduction and is refused. (One-door discipline from noesis write_edge.)
"""

from __future__ import annotations

import hashlib
import json
import uuid
from datetime import datetime, timezone
from pathlib import Path

from .claims import Claim
from .evidence import ARTIFACT_KINDS

SPEC_VERSION = 1
EVENT_TYPES = ("access", "claim", "verdict", "commit", "expire", "flag")

# Hash-chain genesis; chain design ported from noesi-cpa/noesis/audit/trail.py.
GENESIS = "0" * 64


def _entry_hash(prev_hash: str, event: dict) -> str:
    body = {k: v for k, v in event.items() if k not in ("prev_hash", "entry_hash")}
    payload = json.dumps({"prev_hash": prev_hash, "event": body},
                         sort_keys=True, separators=(",", ":"),
                         ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _new_id(prefix: str) -> str:
    return f"{prefix}-{uuid.uuid4().hex[:12]}"


class Ledger:
    """One session's ledger. Instantiate with a path; replays the file if it exists."""

    def __init__(self, path: str | Path):
        self.path = Path(path)
        self._accesses: dict[str, dict] = {}          # event id -> access event
        self._by_locator: dict[tuple[str, str], list[dict]] = {}  # (kind, locator) -> events
        self._claims: dict[str, Claim] = {}
        self._verdicts: dict[str, dict] = {}          # verdict id -> verdict event
        self._verdict_by_claim: dict[str, dict] = {}  # claim id -> latest verdict event
        self._committed: dict[str, Claim] = {}
        self._expired: set[str] = set()
        self._head = GENESIS
        if self.path.exists():
            self._replay()

    # -- append machinery --------------------------------------------------

    def _append(self, event: dict) -> dict:
        event["prev_hash"] = self._head
        event["entry_hash"] = _entry_hash(self._head, event)
        line = json.dumps(event, ensure_ascii=False)
        with self.path.open("a", encoding="utf-8") as f:
            f.write(line + "\n")
        self._head = event["entry_hash"]
        return event

    def _replay(self) -> None:
        with self.path.open("r", encoding="utf-8") as f:
            for n, line in enumerate(f, start=1):
                line = line.strip()
                if not line:
                    continue
                event = json.loads(line)
                if event.get("v") != SPEC_VERSION:
                    raise ValueError(f"{self.path}:{n}: ledger version {event.get('v')!r}, reader speaks v{SPEC_VERSION}")
                etype = event.get("type")
                if etype not in EVENT_TYPES:
                    # LEDGER_SPEC invariant 4: refuse rather than silently half-read.
                    raise ValueError(f"{self.path}:{n}: unknown event type {etype!r}")
                if event.get("prev_hash") != self._head:
                    raise ValueError(f"{self.path}:{n}: hash chain broken — "
                                     "previous-hash link does not match (altered or reordered)")
                if event.get("entry_hash") != _entry_hash(self._head, event):
                    raise ValueError(f"{self.path}:{n}: hash chain broken — "
                                     "entry hash does not match its content (altered)")
                self._head = event["entry_hash"]
                self._index(event)

    def _index(self, event: dict) -> None:
        etype = event["type"]
        if etype == "access":
            self._accesses[event["id"]] = event
            self._by_locator.setdefault((event["kind"], event["locator"]), []).append(event)
        elif etype == "claim":
            claim = Claim.from_dict(event["claim"])
            self._claims[claim.id] = claim
        elif etype == "verdict":
            self._verdicts[event["id"]] = event
            self._verdict_by_claim[event["claim_id"]] = event
        elif etype == "commit":
            self._committed[event["claim_id"]] = self._claims[event["claim_id"]]
        elif etype == "expire":
            self._expired.update(event["claim_ids"])

    # -- recording ---------------------------------------------------------

    def record_access(self, kind: str, locator: str, content_hash: str | None = None,
                      meta: dict | None = None) -> str:
        if kind not in ARTIFACT_KINDS:
            raise ValueError(f"access kind must be one of {ARTIFACT_KINDS}, got {kind!r}")
        event = {"v": SPEC_VERSION, "id": _new_id("ev"), "ts": _now(), "type": "access",
                 "kind": kind, "locator": locator, "content_hash": content_hash,
                 "meta": meta or {}}
        self._append(event)
        self._index(event)
        return event["id"]

    def record_claim(self, claim: Claim) -> str:
        if claim.id in self._claims:
            raise ValueError(f"claim {claim.id} already recorded; claims are immutable")
        event = {"v": SPEC_VERSION, "id": claim.id, "ts": _now(), "type": "claim",
                 "claim": claim.to_dict()}
        self._append(event)
        self._index(event)
        return claim.id

    def record_verdict(self, verdict) -> str:
        """Record a judge Verdict (aletheia.judge.Verdict)."""
        if verdict.claim_id not in self._claims:
            raise ValueError(f"verdict references unrecorded claim {verdict.claim_id}")
        event = {"v": SPEC_VERSION, "id": verdict.id, "ts": _now(), "type": "verdict",
                 "claim_id": verdict.claim_id, "status": verdict.status,
                 "rule": verdict.rule, "reason": verdict.reason,
                 "tier": verdict.tier, "checked": list(verdict.checked)}
        self._append(event)
        self._index(event)
        return event["id"]

    # -- the one door ------------------------------------------------------

    def commit(self, claim_id: str) -> str:
        """The ONE DOOR into committed memory. Everything else is just a recording."""
        # Local import: judge reads the ledger, the ledger re-runs the judge.
        from .judge import AGREE, judge as run_judge

        claim = self._claims.get(claim_id)
        if claim is None:
            raise ValueError(f"cannot commit {claim_id}: claim not recorded in this ledger")
        if claim_id in self._expired:
            raise ValueError(f"cannot commit {claim_id}: claim is expired")
        recorded = self._verdict_by_claim.get(claim_id)
        if recorded is None:
            raise ValueError(f"cannot commit {claim_id}: no verdict recorded (one door)")
        if recorded["status"] != AGREE:
            raise ValueError(
                f"cannot commit {claim_id}: verdict is {recorded['status']!r}, "
                f"only {AGREE!r} claims may enter committed memory"
            )
        fresh = run_judge(claim, self)
        if fresh.status != recorded["status"]:
            raise ValueError(
                f"cannot commit {claim_id}: recorded verdict {recorded['status']!r} does not "
                f"reproduce (judge now says {fresh.status!r}); verdict is stale or forged"
            )
        event = {"v": SPEC_VERSION, "id": _new_id("cm"), "ts": _now(), "type": "commit",
                 "claim_id": claim_id, "verdict_id": recorded["id"]}
        self._append(event)
        self._index(event)
        return event["id"]

    def expire(self, claim_ids: list[str] | None = None,
               reason: str = "session_end_unjudged") -> list[str]:
        """Expire claims so they can never commit. Default: every unjudged claim."""
        if claim_ids is None:
            claim_ids = [cid for cid in self._claims
                         if cid not in self._verdict_by_claim and cid not in self._expired]
        if not claim_ids:
            return []
        event = {"v": SPEC_VERSION, "id": _new_id("xp"), "ts": _now(), "type": "expire",
                 "claim_ids": list(claim_ids), "reason": reason}
        self._append(event)
        self._index(event)
        return list(claim_ids)

    def record_flag(self, claim_ids: list[str], subject: str | None, relation: str | None,
                    reason: str) -> str:
        event = {"v": SPEC_VERSION, "id": _new_id("fl"), "ts": _now(), "type": "flag",
                 "claim_ids": list(claim_ids), "subject": subject, "relation": relation,
                 "reason": reason}
        self._append(event)
        self._index(event)
        return event["id"]

    # -- read-only views ---------------------------------------------------

    def find_access(self, kind: str, locator: str) -> dict | None:
        """Latest access event for (kind, locator), or None. Evidence resolution's anchor."""
        events = self._by_locator.get((kind, locator))
        return events[-1] if events else None

    def committed(self) -> dict[str, Claim]:
        """A copy. Mutating it changes nothing — the door is commit(), not this dict."""
        return dict(self._committed)

    def claims(self) -> dict[str, Claim]:
        return dict(self._claims)

    def verdict_for(self, claim_id: str) -> dict | None:
        event = self._verdict_by_claim.get(claim_id)
        return dict(event) if event else None

    def is_expired(self, claim_id: str) -> bool:
        return claim_id in self._expired

    def chain_head(self) -> str:
        """Current tip of the hash chain — quote it to seal a receipt to this ledger."""
        return self._head
