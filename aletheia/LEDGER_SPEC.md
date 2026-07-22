# ALETHEIA LEDGER SPEC — v1

The session ledger is a single **append-only JSONL** file. One JSON object per line, never
edited, never reordered. Every event carries:

| Field | Meaning |
|---|---|
| `v` | Spec version. This document describes `1`. |
| `id` | Event id: 2-letter type prefix + `-` + 12 hex chars. |
| `ts` | UTC ISO-8601 timestamp. |
| `type` | One of the six event types below. |
| `prev_hash` | The previous event's `entry_hash` (64 zeros for the first event). |
| `entry_hash` | sha256 over `prev_hash` + this event's canonical JSON (chain fields excluded). |

The last two make the ledger a **hash chain** (design ported from
`noesi-cpa/noesis/audit/trail.py`): altering, inserting, deleting, or reordering any
event breaks the chain, and replay reports the exact line. Tamper-*evident*, not
tamper-*proof*: hashes do not authenticate the author — they prove the file you're
reading is the file that was written.

Committed memory, expiry state, and access history are all **derived by replaying the
file** — the ledger is the single source of truth, and a fresh process resumes a session
by replay alone.

## Event types

### `access` (id prefix `ev-`)
Records that an artifact was actually opened/run/fetched this session. Written by
`ledger.record_access()` at the moment of access — never retroactively.

```json
{"v": 1, "id": "ev-a1b2c3d4e5f6", "ts": "2026-07-17T18:00:00+00:00", "type": "access",
 "kind": "file", "locator": "chem_ui/pages/run_detail.py",
 "content_hash": "sha256:…", "meta": {}}
```
`kind` ∈ `file | command | url | tool_call`. `content_hash` is optional but strongly
recommended for `file` (it is what makes staleness detectable).

### `claim` (id prefix `cl-`)
A typed utterance (GRAMMAR.md §1–§3). The claim id doubles as the event id.

```json
{"v": 1, "id": "cl-0011aabbccdd", "ts": "…", "type": "claim",
 "claim": {"id": "cl-0011aabbccdd", "speaker": "model", "text": "…",
           "kind": "assertion", "subject": "run_detail.py", "relation": "implements",
           "obj": "pagination", "tier": "not_assessed", "confidence_word": "confident",
           "confidence_value": 0.9, "evidence": [{"kind": "file", "locator": "…",
           "content_hash": null, "access_event_id": null}], "parents": [],
           "timestamp": "…"}}
```

### `verdict` (id prefix `vd-`)
The judge's decision on one claim (GRAMMAR.md §6). Recorded even when the verdict is bad
news — especially then.

```json
{"v": 1, "id": "vd-99887766aabb", "ts": "…", "type": "verdict",
 "claim_id": "cl-0011aabbccdd", "status": "not_assessed",
 "rule": "unaccessed_reference", "reason": "file 'chem_ui/pages/run_detail.py' has no
 access event in this session", "checked": [{"kind": "file", "locator": "…",
 "resolved": false, "why": "no access event"}]}
```
`status` ∈ `agree | orphan | hollow | reject | not_assessed`. `rule` names the exact judge
rule that fired. Since P1 the event also carries the verdict's `tier` (earlier ledgers
lack it; readers fall back to `unjudged` — the tier was recorded nowhere, so nothing
stronger may be assumed). `checked` lists every evidence pointer with its individual resolution
outcome — this is the receipt's raw material.

### `commit` (id prefix `cm-`)
The one door (GRAMMAR.md §5). Only written when commit succeeds: recorded claim + recorded
`AGREE` verdict for it + the judge **reproduces** that verdict at commit time.

```json
{"v": 1, "id": "cm-1234567890ab", "ts": "…", "type": "commit",
 "claim_id": "cl-…", "verdict_id": "vd-…"}
```

### `expire` (id prefix `xp-`)
Marks claims that were recorded but never judged (or judged and abandoned) as dead:
expired claims can never be committed. Typically written at session end.

```json
{"v": 1, "id": "xp-fedcba987654", "ts": "…", "type": "expire",
 "claim_ids": ["cl-…", "cl-…"], "reason": "session_end_unjudged"}
```

### `flag` (id prefix `fl-`)
A coherence violation (GRAMMAR.md §8). Flags both claims; picks no winner.

```json
{"v": 1, "id": "fl-013579bdf024", "ts": "…", "type": "flag",
 "claim_ids": ["cl-…", "cl-…"], "subject": "run_detail.py", "relation": "line_count",
 "reason": "objects disagree beyond tolerance: '412' vs '388'"}
```

## Invariants

1. **Append-only.** No event is ever rewritten or deleted. Corrections are new events.
2. **Access events precede resolution.** Evidence can only resolve against an access event
   whose `ts` is already in the file — you cannot cite what you have not opened.
3. **Every commit references a verdict event already in the file**, and the verdict is
   re-derived at commit time (deterministic judge ⇒ reproducible).
4. **Unknown event types are an error** under `v: 1` — the reader refuses rather than
   skipping, so a corrupt or newer-versioned ledger cannot be silently half-read.
5. **The chain must verify on replay.** A broken `prev_hash` link or a recomputed
   `entry_hash` mismatch stops the reader cold at the offending line.
