# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""disposition — the auditor's judgment on each finding, and the Summary of
Audit Differences (SAD) that aggregates it against materiality.

A detector produces *candidate* misstatements; only the auditor decides what each
one **is**. Each finding gets a disposition:

* ``cleared``    — investigated, not a misstatement (false positive / satisfactory
                   explanation). Excluded from the SAD.
* ``unadjusted`` — a real misstatement the client will **not** correct. Accumulated
                   on the SAD and weighed against materiality.
* ``adjusted``   — a real misstatement the client **will** correct (a booked
                   adjustment). Tracked, but not in the unadjusted total.
* ``waived``     — below the clearly-trivial threshold; passed.
* ``follow_up``  — needs more work.
* ``undisposed`` — not yet reviewed (the default).

Dispositions are keyed by a stable finding identity (engagement + domain + the
verdict key), so a judgment sticks to a finding across re-runs even as the
receipt hash changes with the parameters.

**Honest limits.** The SAD here aggregates finding *magnitudes*; it does not yet
bifurcate income-statement vs balance-sheet effect or over/understatement
direction, and it treats every unadjusted item as factual (not projected from a
sample). Those are real audit refinements a production SAD needs.
"""

from __future__ import annotations

import json
from pathlib import Path

STATUSES = ("undisposed", "cleared", "unadjusted", "adjusted", "waived", "follow_up")

TRIVIAL_PCT = 0.05        # clearly-trivial threshold = 5% of overall materiality
PERFORMANCE_PCT = 0.75    # performance materiality = 75% of overall materiality

def finding_id(row: dict) -> str:
    """A parameter-independent identity a disposition sticks to across re-runs."""
    return f"{row['engagement']}|{row['domain']}|{row['key']}"


def load(path: str | Path) -> dict:
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def save(path: str | Path, dispositions: dict) -> None:
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps(dispositions, ensure_ascii=False, indent=2), encoding="utf-8")


def set_disposition(dispositions: dict, fid: str, status: str, note: str = "") -> dict:
    """Record (or clear) one finding's disposition; returns the updated map."""
    if status not in STATUSES:
        raise ValueError(f"unknown disposition {status!r}; expected one of {STATUSES}")
    if status == "undisposed":
        dispositions.pop(fid, None)
    else:
        dispositions[fid] = {"status": status, "note": note}
    return dispositions


def apply_dispositions(rows: list[dict], dispositions: dict) -> list[dict]:
    """Attach each finding's recorded disposition (and note) to its row."""
    for r in rows:
        d = dispositions.get(finding_id(r), {})
        r["disposition"] = d.get("status", "undisposed")
        r["note"] = d.get("note", "")
    return rows


def _is_candidate(row: dict) -> bool:
    """Only factual dollar exceptions belong on the SAD.

    An ORPHAN often means missing evidence, not a booked misstatement. Prefer
    the detector's explicit finding class/kind and retain CLASH as a conservative
    compatibility fallback for older rows that predate those classifications.
    """
    if not isinstance(row.get("score"), (int, float)):
        return False
    evidence = row.get("evidence", {}) or {}
    audit_class = row.get("audit_class")
    if audit_class:
        return (audit_class == "exception"
                and row.get("verdict") in ("CLASH", "ORPHAN"))
    finding_class = evidence.get("finding_class")
    if finding_class:
        return finding_class == "PROVED_EXCEPTION"
    kind = evidence.get("kind")
    if kind:
        return kind == "exception"
    return row.get("verdict") == "CLASH"


def summary_of_differences(rows: list[dict], *, materiality: float) -> dict:
    """Aggregate unadjusted misstatements and conclude against materiality."""
    ctt = round(TRIVIAL_PCT * materiality, 2) if materiality else 0.0
    performance = round(PERFORMANCE_PCT * materiality, 2) if materiality else None

    def lines_for(status: str) -> list[dict]:
        # One SAD line per misstatement (finding id); rows sharing an id sum into it.
        groups: dict[str, dict] = {}
        for r in rows:
            if not (_is_candidate(r) and r.get("disposition") == status):
                continue
            fid = finding_id(r)
            g = groups.setdefault(fid, {
                "finding_id": fid, "engagement": r["engagement"],
                "account": (r.get("evidence", {}) or {}).get("account", r["domain"]),
                "reason": r["reason"], "amount": 0.0})
            g["amount"] = round(g["amount"] + abs(r["score"]), 2)
        return sorted(groups.values(), key=lambda x: -x["amount"])

    unadjusted = lines_for("unadjusted")
    adjusted = lines_for("adjusted")
    total_unadjusted = round(sum(x["amount"] for x in unadjusted), 2)
    total_adjusted = round(sum(x["amount"] for x in adjusted), 2)

    # Count unique candidate misstatements (by id), not raw rows.
    cand_status: dict[str, str] = {}
    review_status: dict[str, str] = {}
    for r in rows:
        if _is_candidate(r):
            cand_status[finding_id(r)] = r.get("disposition", "undisposed")
        if (r.get("audit_class") in ("exception", "structural")
                and r.get("verdict") != "AGREE"):
            review_status[finding_id(r)] = r.get("disposition", "undisposed")
    candidates = list(cand_status)
    disposed = sum(1 for s in cand_status.values() if s != "undisposed")
    open_count = sum(1 for s in cand_status.values()
                     if s in ("undisposed", "follow_up"))
    review_open_count = sum(1 for s in review_status.values()
                            if s in ("undisposed", "follow_up"))

    invalid_waivers = []
    for r in rows:
        if not (_is_candidate(r) and r.get("disposition") == "waived"):
            continue
        if abs(float(r["score"])) > ctt:
            invalid_waivers.append(finding_id(r))
    invalid_waivers = sorted(set(invalid_waivers))

    conclusion = None
    if materiality and not open_count and not invalid_waivers:
        conclusion = "immaterial" if total_unadjusted < materiality else "material"

    return {
        "overall_materiality": materiality,
        "performance_materiality": performance,
        "clearly_trivial": ctt,
        "unadjusted": sorted(unadjusted, key=lambda x: -x["amount"]),
        "adjusted_count": len(adjusted),
        "total_unadjusted": total_unadjusted,
        "total_adjusted": total_adjusted,
        "candidates": len(candidates),
        "disposed": disposed,
        "undisposed": len(candidates) - disposed,
        "open_count": open_count,
        "review_items": len(review_status),
        "review_open_count": review_open_count,
        "invalid_waiver_count": len(invalid_waivers),
        "invalid_waivers": invalid_waivers,
        "conclusion": conclusion,
    }
