# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""tools — the agent-facing audit operations, as pure JSON-returning functions.

Each maps to a beat of the audit loop and shares state with the studio (the same
``state/dispositions.json``), so an agent and a human see one engagement. These
are deterministic and side-effect-free except ``dispose_finding`` (persists a
judgment) and ``screen_company`` (a live SEC EDGAR call).
"""

from __future__ import annotations

from noesis.audit.disposition import (
    STATUSES,
    apply_dispositions,
    finding_id,
    load as _load_disp,
    save as _save_disp,
    set_disposition,
    summary_of_differences,
)
from noesis.audit import trail
from noesis.audit.ledger import DEFAULT_PARAMS, _STATE, collect

_DISPO = _STATE / "dispositions.json"
_TRAIL = _STATE / "trail.jsonl"


def _ledger(materiality: float = 0.0, overbill_tol: float = 0.02,
            dup_window: int = 14, benford_marginal: float = 0.015) -> dict:
    data = collect(params={"materiality": materiality, "overbill_tol": overbill_tol,
                           "dup_window": dup_window, "benford_marginal": benford_marginal})
    apply_dispositions(data["rows"], _load_disp(_DISPO))
    return data


def _compact(r: dict) -> dict:
    return {
        "finding_id": finding_id(r),
        "engagement": r["engagement"],
        "verdict": r["verdict"],
        "policy": r["policy"],
        "score": r["score"],
        "reason": r["reason"],
        "disposition": r.get("disposition", "undisposed"),
        "receipt": r["receipt"][:16],
    }


def list_engagements() -> dict:
    """What engagements are available to audit, and how many findings each holds."""
    data = _ledger()
    by_eng: dict[str, int] = {}
    for r in data["rows"]:
        by_eng[r["engagement"]] = by_eng.get(r["engagement"], 0) + 1
    return {
        "engagements": [{**e, "findings": by_eng.get(e["name"], 0)} for e in data["engagements"]],
        "dispositions": list(STATUSES),
        "default_params": DEFAULT_PARAMS,
    }


def run_engagement(materiality: float = 0.0, overbill_tol: float = 0.02,
                   dup_window: int = 14, benford_marginal: float = 0.015) -> dict:
    """Run every procedure under these levers; return the summary, the Summary of
    Audit Differences, all findings (compact), and what was refused.

    Levers: ``materiality`` (overall; clearly-trivial = 5% of it), ``overbill_tol``
    (voucher vs PO), ``dup_window`` (days), ``benford_marginal`` (MAD band).
    """
    data = _ledger(materiality, overbill_tol, dup_window, benford_marginal)
    return {
        "params": data["params"],
        "summary": data["summary"],
        "sad": summary_of_differences(data["rows"], materiality=materiality),
        "findings": [_compact(r) for r in data["rows"]],
        "refusals": data["refusals"],
    }


def list_findings(engagement: str | None = None, verdict: str | None = None,
                  undisposed_only: bool = False, materiality: float = 0.0,
                  limit: int = 200) -> dict:
    """Filter findings for review by engagement, verdict type, or disposition state."""
    data = _ledger(materiality)
    out = []
    for r in data["rows"]:
        if engagement and r["engagement"] != engagement:
            continue
        if verdict and r["verdict"] != verdict:
            continue
        if undisposed_only and r.get("disposition", "undisposed") != "undisposed":
            continue
        out.append(_compact(r))
    return {"count": len(out), "findings": out[:limit]}


def get_finding(finding_id_: str, materiality: float = 0.0) -> dict:
    """Full detail for one finding: evidence, sources, parameters, full receipt."""
    data = _ledger(materiality)
    matches = [r for r in data["rows"] if finding_id(r) == finding_id_]
    if not matches:
        return {"error": "finding not found", "finding_id": finding_id_}
    r = matches[0]
    return {
        "finding_id": finding_id_,
        "engagement": r["engagement"], "domain": r["domain"], "key": r["key"],
        "verdict": r["verdict"], "policy": r["policy"], "sources": r["sources"],
        "score": r["score"], "reason": r["reason"],
        "evidence": r["evidence"], "receipt": r["receipt"],
        "disposition": r.get("disposition", "undisposed"), "note": r.get("note", ""),
        "shares_id_with": len(matches) - 1,   # other rows under the same misstatement
    }


def dispose_finding(finding_id_: str, status: str, note: str = "") -> dict:
    """Record the auditor's judgment on a finding (persisted, shared with the studio).

    ``status`` is one of: undisposed, cleared, unadjusted, adjusted, waived, follow_up.
    ``unadjusted`` accumulates on the Summary of Audit Differences.
    """
    try:
        disp = _load_disp(_DISPO)
        set_disposition(disp, finding_id_, status, note)
        _save_disp(_DISPO, disp)
        entry = trail.append(_TRAIL, {"finding_id": finding_id_, "status": status, "note": note},
                             actor="agent")
        return {"ok": True, "finding_id": finding_id_, "status": status, "note": note,
                "trail_seq": entry["seq"]}
    except ValueError as exc:
        return {"ok": False, "error": str(exc), "valid_statuses": list(STATUSES)}


def verify_trail() -> dict:
    """Verify the tamper-evident decision log; report if it is intact and where not."""
    result = trail.verify(_TRAIL)
    result["events"] = trail.read_events(_TRAIL)
    return result


def summary_of_audit_differences(materiality: float) -> dict:
    """The SAD: aggregate unadjusted misstatements and conclude against materiality."""
    data = _ledger(materiality)
    return summary_of_differences(data["rows"], materiality=materiality)


def audit_gl_file(path: str, fye: str = "") -> dict:
    """Ingest and audit a real client GL/TB CSV: detect columns, run the procedures
    the data supports, refuse the rest, and return sealed findings + coverage.

    ``fye`` (YYYY-MM-DD) enables the near-period-end journal-entry risk flag.
    """
    from datetime import date
    from pathlib import Path

    from noesis.audit.disposition import finding_id
    from noesis.audit.gl import ingest_file
    fye_d = date.fromisoformat(fye) if fye else None
    rep = ingest_file(path, fye=fye_d)
    if "error" in rep:
        return rep
    eng = f"Client GL: {Path(path).stem}"
    findings = []
    for v in rep["verdicts"]:
        row = {"engagement": eng, "domain": v.domain, "key": " · ".join(str(x) for x in v.key)}
        findings.append({
            "finding_id": finding_id(row), "verdict": v.verdict,
            "policy": v.policy, "score": v.score, "reason": v.reason,
            "sources": list(v.sources), "evidence": v.evidence,
            "finding_class": v.evidence.get("finding_class"),
            "receipt": v.receipt_id,
        })
    return {"engagement": eng, "meta": rep["meta"], "foots": rep["foots"],
            "residual": rep["residual"], "checks_ran": rep["checks_ran"],
            "checks_refused": rep["checks_refused"], "structural_coherence": rep["structural_coherence"],
            "findings": findings}


def screen_company(ticker: str, fy: int) -> dict:
    """Forensic-screen a public company from live SEC EDGAR filings (Beneish, Altman).

    A flag is advisory, never a conviction; missing inputs return a refusal, not a
    fabricated score. Needs network access to data.sec.gov.
    """
    try:
        from noesis.fs.edgar import pull, ticker_to_cik
        from noesis.fs.verdicts import screen
        cik = ticker_to_cik(ticker)
        cur, prior = pull(cik, fy)
        return {"ticker": ticker.upper(), "fy": fy,
                "verdicts": [v.to_dict() for v in screen(ticker.upper(), fy, cur, prior)]}
    except Exception as exc:  # noqa: BLE001 — return a clean error the agent can read
        return {"error": str(exc), "ticker": ticker, "fy": fy}
