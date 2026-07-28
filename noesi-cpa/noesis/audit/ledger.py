# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""ledger — the reviewable verdict ledger UI over noesi's audit receipts.

Collects the canonical `SeamVerdict` receipts every engagement emits (the Apollo
reconstruction, and — when the ACL corpus is present — Cypress, Metaphor, and
Rockwood) into one reviewable ledger, and renders a self-contained HTML page.

The page is a *tool*, not a dashboard of scores: each row is a verdict that
expands to its evidence, governing parameters, and full content-addressed
receipt; a materiality slider hides low-magnitude findings and updates the
counts; and a prominent **"Refused / Not Concluded"** panel shows exactly what
the engine declined to conclude — the differentiator no score-only tool exposes.

    python -m noesis.audit.ledger        # writes state/verdict_ledger.html
"""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

_ACL_ROOT = Path("data/external/audit/acl_sample/extracted")
_STATE = Path(__file__).resolve().parent.parent.parent / "state"
_OUT = _STATE / "verdict_ledger.html"
_FS_SNAPSHOT = _STATE / "fs_verdicts.json"


def _row(engagement: str, v: dict) -> dict:
    return {
        "engagement": engagement,
        "domain": v["domain"],
        "verdict": v["verdict"],
        "policy": v["policy"],
        "sources": v.get("sources", []),
        "score": v.get("score"),
        "reason": v.get("reason", ""),
        "receipt": v.get("receipt_id", ""),
        "key": " · ".join(str(x) for x in v.get("key", [])),
        "evidence": v.get("evidence", {}),
    }


DEFAULT_PARAMS = {"materiality": 0.0, "overbill_tol": 0.02, "dup_window": 14, "benford_marginal": 0.015}


def collect(acl_root: str | Path | None = None, params: dict | None = None,
            gl_files: list[str] | None = None) -> dict:
    """Gather every engagement's verdicts and coverage refusals into one ledger.

    ``params`` are the live audit levers (materiality floor, overbill tolerance,
    duplicate window, Benford marginal band); detectors re-run under them so the
    ledger genuinely re-decides, and every finding is re-sealed. ``gl_files`` are
    real client GL/TB CSV paths, each ingested as its own engagement.
    """
    P = dict(DEFAULT_PARAMS)
    if params:
        P.update({k: v for k, v in params.items() if v is not None})
    root = Path(acl_root) if acl_root else _ACL_ROOT
    rows: list[dict] = []
    refusals: list[dict] = []
    engagements: list[dict] = []
    research_ranking: dict | None = None

    # Apollo reconstruction — always available (no corpus needed).
    from noesis.audit.reconstruct import build_apollo
    from noesis.audit.run import run_audit
    rep = run_audit(build_apollo())
    apollo = "Apollo Shoes (reconstructed)"
    for v in rep["verdicts"]:
        rows.append(_row(apollo, v))
    engagements.append({"name": apollo, "note": "reconstructed benchmark — synthetic, no field labels"})
    refusals.append({
        "engagement": apollo, "scope": "grading",
        "item": "precision / recall on real books",
        "reason": "reconstructed benchmark; a real accuracy score needs a maintained answer key",
    })

    # Cypress PCards — prohibited-merchant policy seam.
    cy_acl = root / "ACL_Cypress_PCards" / "ACL_Cypress_PCards.ACL"
    if cy_acl.exists():
        from noesis.audit.policy import cypress_prohibited_merchants
        cy = cypress_prohibited_merchants(str(cy_acl))
        for v in cy["findings"]:
            rows.append(_row("Cypress PCards", v.to_dict()))
        engagements.append({"name": "Cypress PCards",
                            "note": f"{cy['transactions']:,} PCard transactions vs {cy['policy_codes']} prohibited codes"})

    # Metaphor — invalid-product-code (catalog allowlist) seam.
    mp_acl = root / "Metaphor.ACL"
    if mp_acl.exists():
        from noesis.audit.policy import metaphor_invalid_product_codes
        mp = metaphor_invalid_product_codes(str(mp_acl))
        for v in mp["findings"]:
            rows.append(_row("Metaphor", v.to_dict()))
        engagements.append({"name": "Metaphor",
                            "note": f"{mp['transactions']} transactions vs {mp['catalog_codes']} catalog codes"})

    # Rockwood — whole company: referential integrity + AP recovery, with refusals.
    rw_acl = root / "ACL_Rockwood" / "ACL_Rockwood.ACL"
    if rw_acl.exists():
        from noesis.audit.rockwood import coverage_report
        rep = coverage_report(str(rw_acl), overbill_tol=P["overbill_tol"])
        for v in rep["findings"]:
            rows.append(_row("Rockwood", v.to_dict()))
        engagements.append({"name": "Rockwood",
                            "note": f"{rep['tables_mapped']} tables mapped — real company, no answer key"})
        for name, reason in rep["refused_procedures"].items():
            refusals.append({"engagement": "Rockwood", "scope": "procedure", "item": name, "reason": reason})
        for c in rep["ap_recovery"]["checks_refused"]:
            refusals.append({"engagement": "Rockwood", "scope": "AP check", "item": c["check"], "reason": c["reason"]})
        for refusal in rep.get("structural_coherence", {}).get("refusals", []):
            refusals.append({
                "engagement": "Rockwood", "scope": "structural coherence",
                "item": refusal["procedure"], "reason": refusal["reason"],
            })
        for tname, tc in rep["tables"].items():
            for col in tc["refused_fields"]:
                refusals.append({"engagement": "Rockwood", "scope": "column",
                                 "item": f"{tname}.{col}", "reason": "native ACL-binary encoding — not decoded"})
        for j in rep["referential_integrity"]["joins_refused"]:
            refusals.append({"engagement": "Rockwood", "scope": "join", "item": j["join"], "reason": j["reason"]})
        rr = rep.get("structural_coherence", {}).get("research_ranking")
        if rr and rr.get("ranked"):
            from noesis.audit.ranking import apply_materiality
            research_ranking = {
                "engagement": "Rockwood",
                **apply_materiality(rr, P["materiality"]),
            }

    # AP recovery on the real Schmidt cash-disbursements file (public/external data).
    schmidt = root / "Input Data" / "Schmidt Cash Disbursements.csv"
    if schmidt.exists():
        srows, srefs, snote = _schmidt_feed(
            schmidt, dup_window=int(P["dup_window"]), benford_marginal=P["benford_marginal"])
        rows += srows
        refusals += srefs
        engagements.append({"name": "Schmidt Disbursements (public)", "note": snote})

    # fs forensic screens on real SEC EDGAR filings (from a live snapshot, if present).
    if _FS_SNAPSHOT.exists():
        snap = json.loads(_FS_SNAPSHOT.read_text(encoding="utf-8"))
        for v in snap.get("verdicts", []):
            rows.append(_row("SEC EDGAR (public filings)", v))
        engagements.append({
            "name": "SEC EDGAR (public filings)",
            "note": f"Beneish / Altman on {len(snap.get('tickers', []))} tickers, FY{snap.get('fy')} — advisory",
        })

    # Real client GL/TB files, each ingested as its own engagement.
    for gl_path in (gl_files or []):
        from noesis.audit.gl import ingest_file
        rep = ingest_file(gl_path)
        name = f"Client GL: {Path(gl_path).stem}"
        if "error" in rep:
            refusals.append({"engagement": name, "scope": "ingestion",
                             "item": Path(gl_path).name, "reason": rep["error"]})
            engagements.append({"name": name, "note": "could not ingest — " + rep["error"]})
            continue
        for v in rep["verdicts"]:
            rows.append(_row(name, v.to_dict()))
        for c in rep["checks_refused"]:
            refusals.append({"engagement": name, "scope": "GL check",
                             "item": c["check"], "reason": c["reason"]})
        m = rep["meta"]
        engagements.append({"name": name,
                            "note": f"{m['loaded']} lines ({m['kind']}) — real client books, no answer key"})

    # Clearly-trivial cut: exclude dollar EXCEPTIONS below 5% of overall
    # materiality (truly trivial, not accumulated). Items between trivial and
    # materiality stay — they aggregate on the SAD. Advisory (TENSION) always shows.
    from noesis.audit.disposition import TRIVIAL_PCT
    trivial = TRIVIAL_PCT * P["materiality"]
    kept, trivial_excluded = [], 0
    for r in rows:
        if (trivial > 0 and r["verdict"] != "TENSION"
                and isinstance(r["score"], (int, float)) and r["score"] < trivial):
            trivial_excluded += 1
            continue
        kept.append(r)
    rows = kept

    counts: dict[str, int] = {}
    for r in rows:
        counts[r["verdict"]] = counts.get(r["verdict"], 0) + 1
    scores = [r["score"] for r in rows if isinstance(r["score"], (int, float))]

    return {
        "generated": date.today().isoformat(),
        "params": P,
        "engagements": engagements,
        "rows": rows,
        "refusals": refusals,
        "research_ranking": research_ranking,
        "summary": {
            "total": len(rows),
            "by_verdict": counts,
            "refusals": len(refusals),
            "engagements": len(engagements),
            "trivial_excluded": trivial_excluded,
            "max_score": max(scores) if scores else 0,
        },
    }


def _schmidt_feed(csv_path: Path, *, dup_window: int = 14,
                  benford_marginal: float = 0.015) -> tuple[list[dict], list[dict], str]:
    """AP recovery + Benford on the real Schmidt cash-disbursements file.

    ``dup_window`` (days) is the amount/date duplicate-review window and
    ``benford_marginal`` is the MAD above which first-digit conformity is called
    a nonconformity — both are live audit levers.
    """
    import csv as _csv
    from noesis.ap.checks import duplicates_by_amount, splits
    from noesis.ap.reader import ColumnMap, load_records
    from noesis.ap.verdicts import to_verdict
    from noesis.audit.modules import benford_first_digit
    from noesis.seam.verdict import SeamVerdict

    eng = "Schmidt Disbursements (public)"
    src = list(_csv.DictReader(open(csv_path, encoding="latin-1")))
    cmap = ColumnMap(vendor="VENDOR_NAM", amount="CHECK_AMT_", date="DATE1")
    recs, meta = load_records(src, cmap)

    # No invoice/PO/receipt columns: run amount/date duplicate review + split; refuse the rest.
    findings = duplicates_by_amount(recs, window=dup_window) + splits(recs, threshold=10000.0)
    rows = [_row(eng, to_verdict(f).to_dict()) for f in findings]
    refusals = [
        {"engagement": eng, "scope": "AP check", "item": "OVERBILL",
         "reason": "no PO amount in source"},
        {"engagement": eng, "scope": "AP check", "item": "NO_PO / NO_RECEIPT",
         "reason": "no PO or goods-receipt fields in source"},
    ]

    b = benford_first_digit({"journal_entries": [{"amount": r.amount} for r in recs]})
    if b["mad"] is not None:
        advisory = b["mad"] >= benford_marginal
        bv = SeamVerdict(
            domain="ap_forensics", key=("Schmidt", "benford_first_digit"),
            verdict="TENSION" if advisory else "AGREE",
            policy="ap.benford_first_digit_v1",
            sources=("population", "benford_1938"),
            score=round(b["mad"], 6),
            reason=f"first-digit MAD {b['mad']:.4f} "
                   f"{'≥' if advisory else '<'} {benford_marginal} marginal band: "
                   f"{'nonconformity — advisory' if advisory else 'within tolerance'} "
                   "(population-shape signal, not evidence of fraud)",
            evidence={"n": b["n"], "mad": round(b["mad"], 6),
                      "parameters": {"test": "nigrini_first_digit_mad",
                                     "marginal_band": benford_marginal, "window_days": dup_window}},
        )
        rows.append(_row(eng, bv.to_dict()))

    note = f"{meta['loaded']} of {meta['line_items_in']} payments — real disbursements, no answer key"
    return rows, refusals, note


def fs_snapshot(tickers: list[str], fy: int) -> list[dict]:
    """Fetch live SEC EDGAR forensic screens for ``tickers`` (network)."""
    from noesis.fs.edgar import pull, ticker_to_cik
    from noesis.fs.verdicts import screen
    out: list[dict] = []
    for t in tickers:
        try:
            cik = ticker_to_cik(t)
            cur, prior = pull(cik, fy)
            out += [v.to_dict() for v in screen(t.upper(), fy, cur, prior)]
        except Exception as exc:  # noqa: BLE001 — one bad ticker shouldn't sink the snapshot
            print(f"  fs: skipped {t}: {exc}")  # noqa: T201
    return out


def render(data: dict, *, embedded: bool = False) -> str:
    """Render the ledger to HTML. ``embedded=True`` omits the document shell."""
    # Escape "<" so a stray "</script>" in any data string can't break the embed.
    payload = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    body = f"{_STYLE}\n{_MARKUP}\n<script id=\"ledger-data\" type=\"application/json\">{payload}</script>\n{_SCRIPT}"
    if embedded:
        return body
    return (
        "<!doctype html>\n<html lang=\"en\">\n<head>\n<meta charset=\"utf-8\">\n"
        "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">\n"
        "<title>Verdict Ledger — noesi</title>\n</head>\n<body>\n"
        f"{body}\n</body>\n</html>\n"
    )


def main(argv: list[str] | None = None) -> int:
    import argparse
    ap = argparse.ArgumentParser(prog="python -m noesis.audit.ledger", description=__doc__)
    ap.add_argument("--refresh-fs", nargs="+", metavar="TICKER",
                    help="fetch live SEC EDGAR screens for these tickers and snapshot them into the ledger")
    ap.add_argument("--fy", type=int, default=2022, help="fiscal year for --refresh-fs (default 2022)")
    args = ap.parse_args(argv)

    if args.refresh_fs:
        verdicts = fs_snapshot(args.refresh_fs, args.fy)
        _STATE.mkdir(parents=True, exist_ok=True)
        _FS_SNAPSHOT.write_text(json.dumps(
            {"fy": args.fy, "tickers": [t.upper() for t in args.refresh_fs], "verdicts": verdicts},
            ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"fs snapshot: {len(verdicts)} verdicts for {args.refresh_fs} -> {_FS_SNAPSHOT}")  # noqa: T201

    data = collect()
    _OUT.parent.mkdir(parents=True, exist_ok=True)
    _OUT.write_text(render(data), encoding="utf-8")
    s = data["summary"]
    print(f"verdict ledger: {s['total']} verdicts across {s['engagements']} engagements, "  # noqa: T201
          f"{s['refusals']} refusals")
    print(f"written to {_OUT}")  # noqa: T201
    return 0


_STYLE = """<style>
:root{
  --ground:#f6f7f9; --surface:#ffffff; --surface-2:#fbfcfd;
  --ink:#191d27; --muted:#5b6472; --faint:#8a92a0; --hair:#e4e7ec;
  --brass:#8a6d33; --brass-soft:#f0e7d4;
  --clash:#b23b2e; --tension:#9c6b16; --orphan:#2f6398; --agree:#2f7d54;
  --ambig:#6b7280; --error:#8a4a9c;
  --clash-bg:#f8e9e6; --tension-bg:#f6eede; --orphan-bg:#e6eef6; --agree-bg:#e5f0ea; --ambig-bg:#eceef1;
  --shadow:0 1px 2px rgba(20,24,34,.05),0 6px 20px rgba(20,24,34,.05);
  --mono:ui-monospace,"Cascadia Code","SF Mono",Menlo,Consolas,monospace;
  --sans:-apple-system,BlinkMacSystemFont,"Segoe UI",system-ui,sans-serif;
}
@media (prefers-color-scheme:dark){:root{
  --ground:#0e1116; --surface:#161b22; --surface-2:#1b212a;
  --ink:#e7eaf0; --muted:#9099a7; --faint:#6b7482; --hair:#252c37;
  --brass:#c9a55c; --brass-soft:#2a2418;
  --clash:#e0796a; --tension:#deac57; --orphan:#77abdd; --agree:#68bd94;
  --ambig:#9aa3b0; --error:#c088d4;
  --clash-bg:#2a1a17; --tension-bg:#271f13; --orphan-bg:#152230; --agree-bg:#132318; --ambig-bg:#1b2029;
  --shadow:0 1px 2px rgba(0,0,0,.3),0 8px 24px rgba(0,0,0,.35);
}}
:root[data-theme="light"]{
  --ground:#f6f7f9; --surface:#ffffff; --surface-2:#fbfcfd;
  --ink:#191d27; --muted:#5b6472; --faint:#8a92a0; --hair:#e4e7ec;
  --brass:#8a6d33; --brass-soft:#f0e7d4;
  --clash:#b23b2e; --tension:#9c6b16; --orphan:#2f6398; --agree:#2f7d54; --ambig:#6b7280; --error:#8a4a9c;
  --clash-bg:#f8e9e6; --tension-bg:#f6eede; --orphan-bg:#e6eef6; --agree-bg:#e5f0ea; --ambig-bg:#eceef1;
}
:root[data-theme="dark"]{
  --ground:#0e1116; --surface:#161b22; --surface-2:#1b212a;
  --ink:#e7eaf0; --muted:#9099a7; --faint:#6b7482; --hair:#252c37;
  --brass:#c9a55c; --brass-soft:#2a2418;
  --clash:#e0796a; --tension:#deac57; --orphan:#77abdd; --agree:#68bd94; --ambig:#9aa3b0; --error:#c088d4;
  --clash-bg:#2a1a17; --tension-bg:#271f13; --orphan-bg:#152230; --agree-bg:#132318; --ambig-bg:#1b2029;
}
*{box-sizing:border-box}
body{margin:0;background:var(--ground);color:var(--ink);font-family:var(--sans);
  font-size:15px;line-height:1.5;-webkit-font-smoothing:antialiased}
.wrap{max-width:1180px;margin:0 auto;padding:28px 22px 64px}
.eyebrow{font-size:11px;letter-spacing:.14em;text-transform:uppercase;color:var(--brass);font-weight:700}
h1{font-size:26px;letter-spacing:-.01em;margin:.15em 0 .1em;text-wrap:balance}
.sub{color:var(--muted);font-size:14px;margin:0}
.tabnum{font-variant-numeric:tabular-nums}
.mono{font-family:var(--mono)}

header.top{display:flex;justify-content:space-between;align-items:flex-start;gap:16px;flex-wrap:wrap;margin-bottom:22px}
.themetog{border:1px solid var(--hair);background:var(--surface);color:var(--muted);
  border-radius:8px;padding:7px 11px;font:inherit;font-size:13px;cursor:pointer}
.themetog:hover{color:var(--ink);border-color:var(--brass)}

.stats{display:grid;grid-template-columns:repeat(6,1fr);gap:10px;margin-bottom:20px}
.stat{background:var(--surface);border:1px solid var(--hair);border-radius:11px;padding:13px 14px;box-shadow:var(--shadow)}
.stat .n{font-size:23px;font-weight:700;font-variant-numeric:tabular-nums;letter-spacing:-.02em}
.stat .l{font-size:11px;letter-spacing:.05em;text-transform:uppercase;color:var(--muted);margin-top:2px}
.stat.v{border-left:3px solid var(--sv,var(--hair))}
.stat.v .n{color:var(--sv)}

.controls{display:flex;gap:12px;align-items:center;flex-wrap:wrap;background:var(--surface);
  border:1px solid var(--hair);border-radius:12px;padding:12px 14px;margin-bottom:16px;box-shadow:var(--shadow)}
.controls label{font-size:11px;letter-spacing:.05em;text-transform:uppercase;color:var(--muted);margin-right:6px}
select,input[type=search]{font:inherit;font-size:13px;color:var(--ink);background:var(--surface-2);
  border:1px solid var(--hair);border-radius:8px;padding:7px 9px}
input[type=search]{min-width:190px;flex:1}
select:focus,input:focus,.chip:focus,.themetog:focus,.row:focus{outline:2px solid var(--brass);outline-offset:1px}
.chips{display:flex;gap:6px;flex-wrap:wrap}
.chip{border:1px solid var(--hair);background:var(--surface-2);color:var(--muted);border-radius:999px;
  padding:5px 11px;font:inherit;font-size:12.5px;cursor:pointer;font-weight:600;display:flex;align-items:center;gap:6px}
.chip .dot{width:8px;height:8px;border-radius:50%;background:var(--cv,var(--muted))}
.chip[aria-pressed="true"]{color:var(--ink);border-color:var(--cv,var(--brass));background:var(--cvb,var(--brass-soft))}
.chip[aria-pressed="false"]{opacity:.55}
.mat{display:flex;align-items:center;gap:9px;margin-left:auto}
.mat input[type=range]{accent-color:var(--brass);width:150px}
.mat .val{font-family:var(--mono);font-size:12.5px;color:var(--ink);min-width:82px;text-align:right}

.layout{display:grid;grid-template-columns:1fr 320px;gap:18px;align-items:start}
@media (max-width:900px){.layout{grid-template-columns:1fr}.stats{grid-template-columns:repeat(3,1fr)}}

.ledger{display:flex;flex-direction:column;gap:7px}
.sectlabel{display:flex;justify-content:space-between;align-items:baseline;margin:2px 2px 4px}
.sectlabel .hint{font-size:12px;color:var(--faint)}
.row{background:var(--surface);border:1px solid var(--hair);border-left:3px solid var(--sv,var(--hair));
  border-radius:10px;box-shadow:var(--shadow);cursor:pointer;overflow:hidden}
.row .head{display:grid;grid-template-columns:88px 1fr auto;gap:12px;align-items:center;padding:11px 14px}
.pill{font-size:11px;font-weight:700;letter-spacing:.04em;text-transform:uppercase;color:var(--sv);
  background:var(--svb);border-radius:6px;padding:3px 7px;text-align:center;white-space:nowrap}
.row .mid{min-width:0}
.row .reason{white-space:nowrap;overflow:hidden;text-overflow:ellipsis;font-size:14px}
.row .meta{font-size:12px;color:var(--muted);margin-top:2px;display:flex;gap:8px;flex-wrap:wrap;align-items:center}
.tag{font-size:11px;color:var(--muted);background:var(--surface-2);border:1px solid var(--hair);
  border-radius:5px;padding:1px 6px}
.row .amt{text-align:right;font-family:var(--mono);font-variant-numeric:tabular-nums;white-space:nowrap}
.row .amt .s{font-size:15px;font-weight:600}
.row .amt .seal{font-size:11px;color:var(--brass);margin-top:3px;display:flex;align-items:center;gap:4px;justify-content:flex-end}
.seal svg{width:11px;height:11px}
.row .body{display:none;border-top:1px dashed var(--hair);padding:13px 14px;background:var(--surface-2)}
.row.open .body{display:block}
.row.open{border-left-width:5px}
.kv{display:grid;grid-template-columns:130px 1fr;gap:5px 12px;font-size:13px}
.kv dt{color:var(--muted)}
.kv dd{margin:0;font-family:var(--mono);word-break:break-word}
.evgrid{margin-top:11px}
.evgrid h4,.paramh{font-size:11px;letter-spacing:.06em;text-transform:uppercase;color:var(--brass);margin:0 0 6px}
.evtable{width:100%;border-collapse:collapse;font-size:12.5px}
.evtable td{border-top:1px solid var(--hair);padding:4px 8px;vertical-align:top}
.evtable td:first-child{color:var(--muted);width:36%}
.evtable td:last-child{font-family:var(--mono);word-break:break-word}
.params{margin-top:11px;background:var(--brass-soft);border-radius:8px;padding:9px 11px;font-family:var(--mono);font-size:12px}
.receipt{margin-top:11px;font-family:var(--mono);font-size:11.5px;color:var(--muted);word-break:break-all}
.receipt b{color:var(--brass)}
.empty{padding:34px;text-align:center;color:var(--faint);border:1px dashed var(--hair);border-radius:10px}

aside.refused{position:sticky;top:16px;background:var(--surface);border:1px solid var(--hair);
  border-radius:12px;box-shadow:var(--shadow);overflow:hidden}
.refused .stamp{padding:14px 16px 12px;border-bottom:1px solid var(--hair);position:relative}
.refused .stamp .eyebrow{color:var(--clash)}
.refused .stamp h2{font-size:16px;margin:3px 0 2px;letter-spacing:-.01em}
.refused .stamp p{margin:0;font-size:12.5px;color:var(--muted)}
.refused .stamp .mark{position:absolute;top:12px;right:14px;border:2px solid var(--clash);color:var(--clash);
  font-size:10px;font-weight:800;letter-spacing:.08em;text-transform:uppercase;padding:2px 6px;border-radius:5px;
  transform:rotate(6deg);opacity:.8}
.reflist{max-height:560px;overflow-y:auto}
.ref{padding:10px 16px;border-bottom:1px solid var(--hair)}
.ref:last-child{border-bottom:0}
.ref .item{font-family:var(--mono);font-size:12.5px;color:var(--ink)}
.ref .scope{font-size:10px;letter-spacing:.05em;text-transform:uppercase;color:var(--faint);margin-left:6px}
.ref .why{font-size:12px;color:var(--muted);margin-top:3px}
.ref .eng{font-size:11px;color:var(--brass);margin-top:3px}

footer{margin-top:26px;padding-top:16px;border-top:1px solid var(--hair);font-size:12px;color:var(--faint);line-height:1.65}
footer b{color:var(--muted)}
@media (prefers-reduced-motion:reduce){*{transition:none!important}}
</style>"""

_MARKUP = """<div class="wrap">
<header class="top">
  <div>
    <div class="eyebrow">noesi · audit engine</div>
    <h1>Verdict Ledger</h1>
    <p class="sub" id="subtitle"></p>
  </div>
  <button class="themetog" id="themetog" type="button">◐ Theme</button>
</header>

<section class="stats" id="stats"></section>

<div class="controls">
  <span><label for="eng">Engagement</label>
  <select id="eng"><option value="">All</option></select></span>
  <div class="chips" id="chips"></div>
  <input type="search" id="q" placeholder="Search reason, key, policy…" aria-label="Search verdicts">
  <div class="mat">
    <label for="mat">Materiality</label>
    <input type="range" id="mat" min="0" max="100" value="0" aria-label="Materiality threshold">
    <span class="val" id="matval">≥ 0</span>
  </div>
</div>

<div class="layout">
  <main>
    <div class="sectlabel">
      <div class="eyebrow" style="color:var(--muted)">Verdicts</div>
      <div class="hint" id="ledgerhint"></div>
    </div>
    <div class="ledger" id="ledger"></div>
  </main>
  <aside class="refused">
    <div class="stamp">
      <div class="eyebrow">Coverage</div>
      <h2>Refused / Not Concluded</h2>
      <p>What the engine declined to decide — stated, not hidden.</p>
      <span class="mark">Refused</span>
    </div>
    <div class="reflist" id="reflist"></div>
  </aside>
</div>

<footer id="footer"></footer>
</div>"""

_SCRIPT = """<script>
(function(){
  const DATA = JSON.parse(document.getElementById('ledger-data').textContent);
  const VMETA = {
    CLASH:{c:'--clash',b:'--clash-bg'}, TENSION:{c:'--tension',b:'--tension-bg'},
    ORPHAN:{c:'--orphan',b:'--orphan-bg'}, AGREE:{c:'--agree',b:'--agree-bg'},
    AMBIGUOUS:{c:'--ambig',b:'--ambig-bg'}, ERROR:{c:'--error',b:'--ambig-bg'}
  };
  const $ = s => document.querySelector(s);
  const el = (t,c,txt)=>{const e=document.createElement(t); if(c)e.className=c; if(txt!=null)e.textContent=txt; return e;};
  const fmt = n => (typeof n==='number') ? n.toLocaleString(undefined,{maximumFractionDigits:2}) : n;

  // subtitle + footer
  const engNames = DATA.engagements.map(e=>e.name).join(' · ');
  $('#subtitle').textContent = DATA.summary.total + ' sealed verdicts across ' +
    DATA.summary.engagements + ' engagements — generated ' + DATA.generated;
  $('#footer').innerHTML = 'Every row is a canonical <b>noesis-seam-verdict-v1</b> receipt: a content-addressed '+
    'SHA-256 seal over its evidence. Engagements: '+engNames+'. '+
    'These are mechanism results on a publisher tutorial corpus and a reconstructed benchmark — '+
    '<b>real data, no fraud labels</b>, so no precision/recall is claimed. Receipts are reproducible and '+
    'tamper-evident, not signed or independently witnessed.';

  // engagement select
  const engSel = $('#eng');
  DATA.engagements.forEach(e=>{const o=el('option',null,e.name); o.value=e.name; engSel.appendChild(o);});

  // verdict chips
  const present = [...new Set(DATA.rows.map(r=>r.verdict))]
    .sort((a,b)=>DATA.summary.by_verdict[b]-DATA.summary.by_verdict[a]);
  const active = new Set(present);
  const chipsBox = $('#chips');
  present.forEach(v=>{
    const m=VMETA[v]||{c:'--muted',b:'--ambig-bg'};
    const c=el('button','chip'); c.type='button'; c.setAttribute('aria-pressed','true');
    c.style.setProperty('--cv','var('+m.c+')'); c.style.setProperty('--cvb','var('+m.b+')');
    c.appendChild(el('span','dot')); c.appendChild(el('span',null,v+' ('+DATA.summary.by_verdict[v]+')'));
    c.onclick=()=>{active.has(v)?active.delete(v):active.add(v); c.setAttribute('aria-pressed',active.has(v)); render();};
    chipsBox.appendChild(c);
  });

  // materiality slider (magnitude of score; units vary by policy)
  const maxScore = DATA.summary.max_score||0;
  const matEl=$('#mat'), matVal=$('#matval');
  const matAt = ()=> (matEl.value/100)*maxScore;
  matEl.oninput=()=>{matVal.textContent='≥ '+fmt(Math.round(matAt())); render();};

  $('#eng').onchange=render; $('#q').oninput=render;

  function filtered(){
    const eng=engSel.value, q=$('#q').value.trim().toLowerCase(), floor=matAt();
    return DATA.rows.filter(r=>{
      if(eng && r.engagement!==eng) return false;
      if(!active.has(r.verdict)) return false;
      if(floor>0 && (typeof r.score!=='number' || r.score<floor)) return false;
      if(q){ const hay=(r.reason+' '+r.key+' '+r.policy+' '+r.domain).toLowerCase();
        if(!hay.includes(q)) return false; }
      return true;
    });
  }

  const SEAL='<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" '+
    'stroke-linecap="round" stroke-linejoin="round"><path d="M20 6 9 17l-5-5"/></svg>';

  function rowEl(r){
    const m=VMETA[r.verdict]||{c:'--muted',b:'--ambig-bg'};
    const row=el('div','row'); row.tabIndex=0;
    row.style.setProperty('--sv','var('+m.c+')'); row.style.setProperty('--svb','var('+m.b+')');
    const head=el('div','head');
    head.appendChild(el('div','pill',r.verdict));
    const mid=el('div','mid');
    mid.appendChild(el('div','reason',r.reason));
    const meta=el('div','meta');
    meta.appendChild(el('span','tag',r.engagement));
    meta.appendChild(el('span','tag mono',r.policy));
    const k=el('span','mono',r.key); k.style.color='var(--faint)'; k.style.overflow='hidden';
    k.style.textOverflow='ellipsis'; k.style.whiteSpace='nowrap'; k.style.maxWidth='260px';
    meta.appendChild(k);
    mid.appendChild(meta);
    head.appendChild(mid);
    const amt=el('div','amt');
    amt.appendChild(el('div','s', r.score==null?'—':fmt(r.score)));
    const seal=el('div','seal'); seal.innerHTML=SEAL+'<span>'+r.receipt.slice(0,8)+'</span>'; amt.appendChild(seal);
    head.appendChild(amt);
    row.appendChild(head);

    const body=el('div','body');
    const kv=el('dl','kv');
    [['verdict',r.verdict],['domain',r.domain],['policy',r.policy],
     ['sources',(r.sources||[]).join('  ⇄  ')],['score',r.score==null?'—':fmt(r.score)]]
     .forEach(([a,b])=>{kv.appendChild(el('dt',null,a)); kv.appendChild(el('dd',null,String(b)));});
    body.appendChild(kv);

    const ev=Object.entries(r.evidence||{}).filter(([k])=>k!=='parameters');
    if(ev.length){
      const g=el('div','evgrid'); g.appendChild(el('h4',null,'Evidence'));
      const t=el('table','evtable'); const tb=el('tbody');
      ev.forEach(([a,b])=>{const tr=el('tr'); tr.appendChild(el('td',null,a));
        tr.appendChild(el('td',null, b==null?'—':(typeof b==='object'?JSON.stringify(b):String(b)))); tb.appendChild(tr);});
      t.appendChild(tb); g.appendChild(t); body.appendChild(g);
    }
    const params=(r.evidence||{}).parameters;
    if(params){
      const p=el('div','params');
      p.appendChild(el('div','paramh','Procedure parameters'));
      p.appendChild(el('div',null,Object.entries(params).map(([k,v])=>k+'='+v).join('   ')));
      body.appendChild(p);
    }
    const rc=el('div','receipt'); rc.innerHTML='<b>receipt</b> '+r.receipt; body.appendChild(rc);
    row.appendChild(body);

    const toggle=()=>row.classList.toggle('open');
    head.onclick=toggle;
    row.onkeydown=e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();toggle();}};
    return row;
  }

  function render(){
    const rows=filtered();
    const box=$('#ledger'); box.innerHTML='';
    const hidden=DATA.rows.length-rows.length;
    $('#ledgerhint').textContent = rows.length+' shown'+(hidden>0?'  ·  '+hidden+' filtered out':'');
    if(!rows.length){ box.appendChild(el('div','empty','No verdicts match these filters.')); }
    else rows.forEach(r=>box.appendChild(rowEl(r)));
    renderStats(rows);
  }

  function renderStats(rows){
    const box=$('#stats'); box.innerHTML='';
    const counts={}; rows.forEach(r=>counts[r.verdict]=(counts[r.verdict]||0)+1);
    const tiles=[['Verdicts shown',rows.length,null]];
    present.forEach(v=>tiles.push([v, counts[v]||0, VMETA[v]]));
    tiles.push(['Not concluded', DATA.summary.refusals, {c:'--brass'}]);
    tiles.forEach(([label,n,m])=>{
      const s=el('div','stat'+(m?' v':''));
      if(m) s.style.setProperty('--sv','var('+m.c+')');
      s.appendChild(el('div','n',String(n)));
      s.appendChild(el('div','l',label));
      box.appendChild(s);
    });
  }

  // refusals panel
  const rl=$('#reflist');
  DATA.refusals.forEach(f=>{
    const d=el('div','ref');
    const it=el('div','item'); it.textContent=f.item; it.appendChild(el('span','scope',f.scope)); d.appendChild(it);
    d.appendChild(el('div','why',f.reason));
    d.appendChild(el('div','eng',f.engagement));
    rl.appendChild(d);
  });

  // theme toggle
  const root=document.documentElement;
  $('#themetog').onclick=()=>{
    const cur=root.getAttribute('data-theme')
      || (matchMedia('(prefers-color-scheme:dark)').matches?'dark':'light');
    root.setAttribute('data-theme', cur==='dark'?'light':'dark');
  };

  render();
})();
</script>"""


if __name__ == "__main__":
    raise SystemExit(main())
