# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""trail — a tamper-evident, append-only log of the auditor's decisions.

Every disposition (the human-in-the-loop judgment on a finding) is appended as a
hash-chained entry: each entry's hash covers the previous entry's hash, so any
later alteration, insertion, or deletion breaks the chain and ``verify`` reports
exactly where. This is the decision record that matters most in an audit —
*who concluded what, and when* — made defensible.

It is local-first (a JSONL file on the auditor's machine) and does not leave the
box. Signing with a per-engagement key is the next step; a hash chain already
detects tampering, it just doesn't yet prove *who* authored it.
"""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

GENESIS = "0" * 64


def _entry_hash(prev_hash: str, seq: int, ts: str, event: dict) -> str:
    payload = json.dumps(
        {"seq": seq, "ts": ts, "event": event, "prev_hash": prev_hash},
        sort_keys=True, separators=(",", ":"), ensure_ascii=False,
    ).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def _read(path: Path) -> list[dict]:
    if not Path(path).exists():
        return []
    out = []
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line:
            out.append(json.loads(line))
    return out


def append(path: str | Path, event: dict, *, actor: str = "local") -> dict:
    """Append one decision to the chain and return the sealed entry."""
    path = Path(path)
    entries = _read(path)
    prev = entries[-1]["entry_hash"] if entries else GENESIS
    seq = len(entries)
    ts = datetime.now(timezone.utc).isoformat()
    body = {**event, "actor": actor}
    entry = {
        "seq": seq, "ts": ts, "event": body, "prev_hash": prev,
        "entry_hash": _entry_hash(prev, seq, ts, body),
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(entry, ensure_ascii=False) + "\n")
    return entry


def verify(path: str | Path) -> dict:
    """Walk the chain; report whether it is intact and where it breaks."""
    entries = _read(path)
    prev = GENESIS
    for i, e in enumerate(entries):
        if e.get("seq") != i:
            return _broken(i, "sequence number out of order", len(entries))
        if e.get("prev_hash") != prev:
            return _broken(i, "previous-hash link does not match", len(entries))
        recomputed = _entry_hash(prev, e["seq"], e["ts"], e["event"])
        if recomputed != e.get("entry_hash"):
            return _broken(i, "entry hash does not match its content (altered)", len(entries))
        prev = e["entry_hash"]
    return {"ok": True, "entries": len(entries), "head": prev if entries else GENESIS,
            "broken_at": None}


def _broken(i: int, reason: str, total: int) -> dict:
    return {"ok": False, "entries": total, "broken_at": i, "reason": reason}


def read_events(path: str | Path) -> list[dict]:
    """The recorded decisions in order (event bodies with seq/ts)."""
    return [{"seq": e["seq"], "ts": e["ts"], **e["event"]} for e in _read(path)]


def read_chain(path: str | Path) -> list[dict]:
    """The full sealed entries, including ``prev_hash`` and ``entry_hash`` — the
    self-verifying decision record to embed in an evidence packet."""
    return _read(path)


def main(argv: list[str] | None = None) -> int:
    import argparse
    from pathlib import Path as _P

    ap = argparse.ArgumentParser(prog="python -m noesis.audit.trail",
                                 description="verify the tamper-evident decision trail")
    ap.add_argument("--file", default=str(_P(__file__).resolve().parents[2] / "state" / "trail.jsonl"))
    args = ap.parse_args(argv)
    r = verify(args.file)
    if r["ok"]:
        print(f"trail OK: {r['entries']} decisions, chain intact (head {r['head'][:16]}…)")  # noqa: T201
        return 0
    print(f"trail BROKEN at entry {r['broken_at']}: {r['reason']} "  # noqa: T201
          f"({r['entries']} entries)")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
