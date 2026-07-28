# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""evidence_packet — a portable, reperformable evidence packet (receipt v2).

A sealed ``SeamVerdict`` proves *what the engine decided*. An evidence packet is
the investigator-ready handoff around it: for every finding it bundles the receipt,
its source-row lineage, the values/tolerances/intermediate figures, the coverage
context and stated limits, and the human disposition **with its hash-chained trail
entries** — everything another auditor needs to reperform the work or accept the
conclusion. The whole packet is content-hashed so it is itself tamper-evident.

Honest limits (carried in the packet): a content hash makes a packet tamper-evident,
it does **not** authenticate the source document, prove extraction completeness, or
prove authorship or time of existence. Signing and independent timestamping are
future controls, not claimed here.

    python -m noesis.audit.evidence_packet --acl <engagement.ACL> \
        --materiality 100000 --out packet.json --workpaper workpaper.html
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
from html import escape
import json
from pathlib import Path

from noesis.audit import trail
from noesis.audit.disposition import load as load_dispositions
from noesis.audit.engagement_view import (
    _WORKFLOW,
    _ev_val,
    _finding_id,
    sad,
    workflow_snapshot,
)
from noesis.audit.ledger import _STYLE
from noesis.audit.structural import content_hash

PACKET_VERSION = "noesis-evidence-packet-v2"
_STATE = Path(__file__).resolve().parent.parent.parent / "state"
_DISPO = _STATE / "dispositions.json"
_TRAIL = _STATE / "trail.jsonl"

_SEAL_DISCLAIMER = (
    "A content hash makes this packet tamper-evident; it does not authenticate the "
    "source document, prove extraction completeness, or prove authorship or time of "
    "existence. Signing and independent timestamping are future controls."
)


def _cap_value(val, limit: int = 25):
    """Cap a long list value so a batch receipt cannot bloat the packet; the
    finding's own seal (e.g. cleared_seal) still lets the full set be verified."""
    if isinstance(val, list) and len(val) > limit:
        return {"sample": val[:limit], "total": len(val),
                "note": "truncated; full set verifiable via the finding's seal"}
    return val


def _finding_packet(item: dict, company: str, dispositions: dict,
                    trail_by_fid: dict) -> dict:
    v = item["verdict"]
    tags = item["tags"]
    ev = dict(v.get("evidence", {}))
    fid = _finding_id(company, v)
    disp = dispositions.get(fid, {})
    reserved = {"source_rows", "limits", "finding_class", "mechanism", "parameters"}
    return {
        "finding_id": fid,
        "receipt": v,  # the full sealed SeamVerdict, receipt_id included
        "classification": {
            "finding_class": ev.get("finding_class"),
            "cycle": tags["cycle"], "assertion": tags["assertion"],
            "phase": tags["phase"], "class": tags["class"],
        },
        "mechanism": ev.get("mechanism"),
        "source_lineage": ev.get("source_rows", []),
        "values": {k: _cap_value(val) for k, val in ev.items() if k not in reserved},
        "parameters": ev.get("parameters"),
        "limits": ev.get("limits"),
        "disposition": {
            "status": disp.get("status", "undisposed"),
            "note": disp.get("note", ""),
            "trail": trail_by_fid.get(fid, []),
        },
    }


def build_engagement_packet(
    report: dict, *, dispo_path: str | Path = _DISPO,
    trail_path: str | Path = _TRAIL, materiality: float = 0.0,
    workflow_path: str | Path = _WORKFLOW,
    engagement_files: list[dict] | None = None,
) -> dict:
    """Assemble the full engagement evidence packet and seal it."""
    dispositions = load_dispositions(dispo_path)
    chain = trail.read_chain(trail_path)
    trail_by_fid: dict[str, list] = {}
    for entry in chain:
        fid = entry.get("event", {}).get("finding_id")
        if fid is not None:
            trail_by_fid.setdefault(fid, []).append(entry)

    workflow_state = workflow_snapshot(
        report, state_path=workflow_path, dispo_path=dispo_path,
        trail_path=trail_path,
    )
    all_verdicts = list(report["verdicts"])
    seen = {item.get("receipt_id") for item in all_verdicts}
    for run in workflow_state.get("procedure_runs", []):
        if run.get("status") != "completed":
            continue
        for item in run.get("findings", []):
            if item.get("receipt_id") not in seen:
                all_verdicts.append(item)
                seen.add(item.get("receipt_id"))
    findings = [
        _finding_packet(item, report["company"], dispositions, trail_by_fid)
        for item in all_verdicts
    ]
    disp_counts: dict[str, int] = {}
    for f in findings:
        s = f["disposition"]["status"]
        disp_counts[s] = disp_counts.get(s, 0) + 1
    packet = {
        "packet_version": PACKET_VERSION,
        "generated": datetime.now(timezone.utc).isoformat(),
        "software": {"name": "noesi", "receipt_schema": "noesis-seam-verdict-v1"},
        "engagement": {
            "company": report["company"], "fye": report["fye"],
            "cycles": report["summary"]["cycles"],
        },
        "source_files": (engagement_files if engagement_files is not None
                         else report.get("source_files", [])),
        "coverage": {
            "summary": report["summary"], "by_cycle": report["coverage"],
        },
        "disposition_summary": disp_counts,
        "trail": {**trail.verify(trail_path), "records": len(chain)},
        "audit_workflow": {
            "engagement_id": workflow_state["engagement_id"],
            "materiality": workflow_state["materiality"],
            "stages": workflow_state["stages"],
            "risks": workflow_state["risks"],
            "controls": workflow_state["controls"],
            "procedures": workflow_state["procedures"],
            "procedure_runs": workflow_state.get("procedure_runs", []),
            "procedure_run_history": workflow_state.get("procedure_run_history", {}),
            "procedure_summary": workflow_state["procedure_summary"],
            "evidence_requests": workflow_state["evidence_requests"],
            "evidence_request_summary": workflow_state.get(
                "evidence_request_summary", {}),
            "open_evidence_requests": workflow_state.get(
                "open_evidence_requests", []),
            "team": workflow_state.get("team", {}),
            "data_sources": workflow_state.get("data_sources", []),
            "workpaper_lock": workflow_state.get("workpaper_lock", {}),
            "lock_history": workflow_state.get("lock_history", []),
            "scope": workflow_state["scope"],
            "completion": workflow_state["completion"],
            "readiness": workflow_state["readiness"],
        },
        "findings": findings,
        "refusals": report["refusals"],
        "limits": _SEAL_DISCLAIMER,
    }
    if report.get("field_intake"):
        packet["field_intake"] = report["field_intake"]
    if materiality:
        effective_report = {**report, "verdicts": all_verdicts}
        packet["summary_of_audit_differences"] = sad(
            effective_report, materiality, dispo_path=dispo_path)
    elif workflow_state["materiality"].get("amount"):
        packet["summary_of_audit_differences"] = workflow_state["sad"]
    packet["packet_seal"] = content_hash(packet)
    return packet


# ── Human-readable workpaper ────────────────────────────────────────────────

def _kv(pairs) -> str:
    return "".join(
        f"<dt>{escape(str(k))}</dt><dd>{escape(str(v))}</dd>"
        for k, v in pairs if v not in (None, "", [])
    )


def _finding_card(f: dict) -> str:
    r = f["receipt"]
    c = f["classification"]
    disp = f["disposition"]
    lineage = "".join(
        f"<tr><td>{escape(str(s.get('table', '')))}</td>"
        f"<td>{escape(str(s.get('row', '')))}</td>"
        f"<td>{escape(str(s.get('record_id', '')))}</td>"
        f"<td class='mono'>{escape(str(s.get('content_hash', ''))[:16])}</td></tr>"
        for s in f["source_lineage"]
    )
    lineage_html = (
        f"<h4>Source lineage</h4><table class='evtable'><thead><tr><th>table</th>"
        f"<th>row</th><th>record id</th><th>row hash</th></tr></thead><tbody>{lineage}"
        f"</tbody></table>" if lineage else ""
    )
    values = "".join(
        f"<tr><td>{escape(k)}</td><td>{escape(_ev_val(v))}</td></tr>"
        for k, v in (f["values"] or {}).items()
    )
    values_html = (f"<h4>Figures</h4><table class='evtable'><tbody>{values}</tbody></table>"
                   if values else "")
    trail_rows = "".join(
        f"<tr><td>{e.get('seq')}</td><td class='mono'>{escape(str(e.get('ts', '')))}</td>"
        f"<td>{escape(str(e.get('event', {}).get('status', '')))}</td>"
        f"<td>{escape(str(e.get('event', {}).get('actor', '')))}</td>"
        f"<td class='mono'>{escape(str(e.get('entry_hash', ''))[:16])}</td></tr>"
        for e in disp["trail"]
    )
    trail_html = (
        f"<h4>Decision trail</h4><table class='evtable'><thead><tr><th>seq</th>"
        f"<th>when</th><th>status</th><th>actor</th><th>entry hash</th></tr></thead>"
        f"<tbody>{trail_rows}</tbody></table>" if trail_rows else ""
    )
    params = f["parameters"]
    params_html = (f"<div class='params'>{escape(', '.join(f'{k}={v}' for k, v in params.items()))}</div>"
                   if params else "")
    return (
        f"<article class='card'>"
        f"<div class='cardhead'><span class='pill'>{escape(r['verdict'])}</span>"
        f"<span class='ctag'>{escape(c['cycle'])} · {escape(c['assertion'])} · "
        f"{escape(c['class'])}</span>"
        f"<span class='dstat d-{escape(disp['status'])}'>{escape(disp['status'].replace('_',' '))}</span></div>"
        f"<p class='reason'>{escape(r.get('reason', ''))}</p>"
        f"<dl class='kv'>{_kv([('finding id', f['finding_id']), ('policy', r['policy']), ('mechanism', f['mechanism']), ('score', r.get('score')), ('note', disp['note'])])}</dl>"
        f"{values_html}{params_html}{lineage_html}{trail_html}"
        f"<div class='limits'>{escape(f['limits'] or '')}</div>"
        f"<div class='receipt'><b>receipt</b> {escape(r.get('receipt_id', ''))}</div>"
        f"</article>"
    )


def render_workpaper(packet: dict, *, embedded: bool = False) -> str:
    eng = packet["engagement"]
    tr = packet["trail"]
    wf = packet.get("audit_workflow", {})
    readiness = wf.get("readiness", {})
    blockers = readiness.get("blockers", [])
    blocker_rows = "".join(
        f"<li><b>{escape(str(b.get('code', '')).replace('_', ' ').lower())}</b> "
        f"({int(b.get('count', 0))})</li>" for b in blockers
    )
    blocker_list = f"<ul class='refs'>{blocker_rows}</ul>" if blocker_rows else ""
    completion_rows = "".join(
        f"<tr><td>{escape(name.replace('_', ' '))}</td>"
        f"<td>{'complete' if record.get('done') else 'open'}</td>"
        f"<td>{escape(str(record.get('note', '')))}</td>"
        f"<td class='mono'>{escape(', '.join(e.get('name', 'evidence') + ':' + e.get('sha256', '')[:12] for e in record.get('evidence', [])))}</td></tr>"
        for name, record in wf.get("completion", {}).items()
    )
    completion_table = (
        "<table class='evtable'><thead><tr><th>procedure</th><th>status</th>"
        "<th>workpaper reference / conclusion</th><th>evidence hash</th></tr></thead>"
        f"<tbody>{completion_rows}</tbody></table>"
    ) if completion_rows else ""
    procedure_rows = "".join(
        f"<tr><td>{escape(str(item.get('name', '')))}</td>"
        f"<td>{escape(str(item.get('cycle', '')))}</td>"
        f"<td>{escape(str(item.get('effective_status') or item.get('status', '')))}</td>"
        f"<td>{escape(str(item.get('execution_status', '')))}</td>"
        f"<td>{escape(str(item.get('selection_rationale', '')))}</td></tr>"
        for item in wf.get("procedures", [])
    )
    procedure_table = (
        "<h3>Procedure coverage</h3><table class='evtable'><thead><tr>"
        "<th>procedure</th><th>cycle</th><th>coverage</th><th>run</th>"
        "<th>selection rationale</th></tr></thead>"
        f"<tbody>{procedure_rows}</tbody></table>"
    ) if procedure_rows else ""
    run_rows = "".join(
        f"<tr><td>{escape(str(run.get('name', run.get('procedure_id', ''))))}</td>"
        f"<td>{escape(str(run.get('status', '')))}</td>"
        f"<td>{int(run.get('summary', {}).get('population', 0) or 0)}</td>"
        f"<td>{int(run.get('summary', {}).get('exceptions', 0) or 0)}</td>"
        f"<td>{escape(str(run.get('review_status', 'not_reviewed')).replace('_', ' '))}</td>"
        f"<td>{escape(str(run.get('reviewed_by', '')))}</td>"
        f"<td class='mono'>{escape(', '.join(str(item.get('sha256', ''))[:12] for item in run.get('inputs', []) if item.get('sha256')))}</td></tr>"
        for run in wf.get("procedure_runs", [])
    )
    run_table = (
        "<h3>Incremental procedure runs</h3><table class='evtable'><thead><tr>"
        "<th>procedure</th><th>run</th><th>population</th><th>exceptions</th>"
        "<th>review</th><th>reviewer</th><th>input hashes</th></tr></thead>"
        f"<tbody>{run_rows}</tbody></table>"
    ) if run_rows else ""
    team = wf.get("team", {})
    source_rows = "".join(
        f"<tr><td>{escape(str(source.get('role', '')))}</td>"
        f"<td>{escape(str(source.get('source_file', '')))}</td>"
        f"<td>{escape(str(source.get('current', {}).get('extraction_result', 'pending')))}</td>"
        f"<td>{escape(str(source.get('current', {}).get('transformation_result', 'pending')))}</td>"
        f"<td>{escape(str(source.get('current', {}).get('reviewed_by', '')))}</td>"
        f"<td class='mono'>{escape(str(source.get('sha256', ''))[:16])}</td></tr>"
        for source in wf.get("data_sources", [])
    )
    review_table = (
        "<h3>Engagement team and data approvals</h3>"
        f"<p>Preparer: {escape(str(team.get('preparer', '')))} · Reviewer: "
        f"{escape(str(team.get('reviewer', '')))} · Partner: "
        f"{escape(str(team.get('engagement_partner', '')))}</p>"
        "<table class='evtable'><thead><tr><th>role</th><th>source</th>"
        "<th>extraction</th><th>transformation</th><th>reviewer</th><th>hash</th>"
        f"</tr></thead><tbody>{source_rows}</tbody></table>"
    ) if source_rows or any(team.values()) else ""
    lock = wf.get("workpaper_lock", {})
    lock_block = (
        "<h3>Workpaper lock</h3>"
        f"<p>Status: <b>{escape(str(lock.get('status', 'unlocked')))}</b> · "
        f"snapshot <span class='mono'>{escape(str(lock.get('snapshot_hash', '')))}</span> · "
        f"by {escape(str(lock.get('locked_by') or lock.get('unlocked_by') or ''))}</p>"
    ) if lock else ""
    request_list = "".join(
        f"<li><b>{escape(str(item.get('kind', '')))}: "
        f"{escape(str(item.get('item', '')))}</b> — "
        f"{escape(str(item.get('status', 'open')).replace('_', ' '))}; "
        f"review {escape(str(item.get('review_status', 'not_reviewed')).replace('_', ' '))}; "
        f"unlocks {escape(', '.join(item.get('unlocks', [])))}"
        f"{' — evidence ' + escape(', '.join(e.get('name', '') + ':' + e.get('sha256', '')[:12] for e in item.get('evidence', []))) if item.get('evidence') else ''}</li>"
        for item in wf.get("evidence_requests", [])
    )
    requests_block = (
        f"<h3>Evidence request register</h3><ul class='refs'>{request_list}</ul>"
        if request_list else ""
    )
    ready = bool(readiness.get("ready"))
    state_class = "ready" if ready else "blocked"
    state_label = "Ready for auditor evaluation" if ready else "Completion blocked"
    workflow_block = (
        f"<section class='wp'><h2>Completion readiness</h2>"
        f"<div class='completion-state {state_class}'><b>{state_label}</b>"
        f"<span>{escape(str(readiness.get('report_implication', 'not_ready')).replace('_', ' '))}</span>"
        f"</div>"
        f"{blocker_list}"
        f"{procedure_table}{run_table}{review_table}{lock_block}{requests_block}"
        f"{completion_table}"
        f"</section>"
    ) if readiness else ""
    sad_block = ""
    s = packet.get("summary_of_audit_differences")
    if s:
        rows = "".join(
            f"<tr><td>{escape(x['reason'])}</td><td class='amt'>${x['amount']:,.0f}</td></tr>"
            for x in s["unadjusted"]
        ) or "<tr><td colspan=2>No unadjusted misstatements.</td></tr>"
        concl = s["conclusion"]
        if concl == "immaterial":
            conclusion_text = (
                f"Aggregate unadjusted differences are below materiality "
                f"${s['overall_materiality']:,.0f}. This is a SAD result, not an audit opinion."
            )
        elif concl == "material":
            conclusion_text = (
                f"Aggregate unadjusted differences meet or exceed materiality "
                f"${s['overall_materiality']:,.0f}; adjustment and reporting effects require evaluation."
            )
        elif s.get("open_count"):
            conclusion_text = (
                f"No SAD conclusion: {s['open_count']} candidate misstatement(s) remain unresolved."
            )
        elif s.get("invalid_waiver_count"):
            conclusion_text = (
                f"No SAD conclusion: {s['invalid_waiver_count']} waiver(s) exceed the clearly-trivial threshold."
            )
        else:
            conclusion_text = "No SAD conclusion: set materiality and resolve the review queue."
        sad_block = (
            f"<section class='wp'><h2>Summary of Audit Differences</h2>"
            f"<table class='evtable'><tbody>{rows}"
            f"<tr class='tot'><td>Aggregate unadjusted</td>"
            f"<td class='amt'>${s['total_unadjusted']:,.0f}</td></tr></tbody></table>"
            f"<p class='concl {('ok' if concl=='immaterial' else 'bad' if concl=='material' else '')}'>"
            f"{escape(conclusion_text)}</p></section>"
        )
    cards = "".join(_finding_card(f) for f in packet["findings"])
    refs = "".join(
        f"<li><b>{escape(str(r.get('procedure') or r.get('check') or r.get('item') or 'refused'))}</b> — "
        f"{escape(str(r.get('reason', '')))}</li>"
        for r in packet["refusals"]
    ) or "<li>No procedures were refused.</li>"
    trail_state = "intact" if tr.get("ok") else f"BROKEN at entry {tr.get('broken_at')}"
    body = (
        f"{_STYLE}{_WP_STYLE}"
        f"<div class='wrap'><header class='top'><div>"
        f"<div class='eyebrow'>noesi · evidence packet</div>"
        f"<h1>Workpaper — {escape(eng['company'])}</h1>"
        f"<p class='sub'>FYE {escape(eng['fye'] or 'n/a')} · {len(packet['findings'])} findings · "
        f"trail {escape(trail_state)} ({tr.get('records', 0)} decisions) · "
        f"generated {escape(packet['generated'][:19])}</p></div></header>"
        f"{workflow_block}{sad_block}"
        f"<section class='wp'><h2>Findings &amp; evidence</h2>{cards}</section>"
        f"<section class='wp'><h2>Scope — refused / not concluded</h2><ul class='refs'>{refs}</ul></section>"
        f"<footer>{escape(packet['limits'])} Packet seal "
        f"<span class='mono'>{escape(packet['packet_seal'])}</span>.</footer></div>"
    )
    if embedded:
        return body
    return (
        '<!doctype html>\n<html lang="en">\n<head>\n<meta charset="utf-8">\n'
        '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
        f'<title>Workpaper — {escape(eng["company"])} — noesi</title>\n</head>\n'
        f'<body>\n{body}\n</body>\n</html>\n'
    )


_WP_STYLE = """<style>
.wp{margin:20px 0}
.wp h2{font-size:16px;margin:0 0 10px;letter-spacing:-.01em}
.card{background:var(--surface);border:1px solid var(--hair);border-left:3px solid var(--brass);
  border-radius:11px;box-shadow:var(--shadow);padding:14px 16px;margin-bottom:12px}
.cardhead{display:flex;align-items:center;gap:10px;flex-wrap:wrap;margin-bottom:6px}
.cardhead .pill{font-size:11px;font-weight:700;letter-spacing:.04em;text-transform:uppercase;
  color:var(--brass);background:var(--brass-soft);border-radius:6px;padding:3px 7px}
.cardhead .ctag{font-size:11.5px;color:var(--muted);font-family:var(--mono)}
.cardhead .dstat{margin-left:auto;font-size:10px;font-weight:700;text-transform:uppercase;
  letter-spacing:.04em;border:1px solid currentColor;border-radius:5px;padding:2px 6px;color:var(--muted)}
.dstat.d-unadjusted{color:var(--clash)} .dstat.d-adjusted{color:var(--orphan)}
.dstat.d-cleared{color:var(--agree)} .dstat.d-follow_up{color:var(--tension)}
.card .reason{font-size:14px;margin:2px 0 10px}
.card h4{font-size:10.5px;letter-spacing:.06em;text-transform:uppercase;color:var(--brass);margin:12px 0 5px}
.card .limits{margin-top:10px;font-size:12px;color:var(--muted);font-style:italic}
.card .receipt{margin-top:8px;font-family:var(--mono);font-size:11px;color:var(--faint);word-break:break-all}
.card .params{margin-top:8px;font-family:var(--mono);font-size:12px;background:var(--brass-soft);
  border-radius:7px;padding:7px 9px}
.evtable{width:100%;border-collapse:collapse;font-size:12.5px}
.evtable th{text-align:left;font-size:10px;letter-spacing:.05em;text-transform:uppercase;color:var(--faint);
  padding:4px 8px;border-bottom:1px solid var(--hair)}
.evtable td{border-top:1px solid var(--hair);padding:4px 8px;vertical-align:top;word-break:break-word}
.evtable td.amt{text-align:right;font-family:var(--mono);font-variant-numeric:tabular-nums}
.evtable tr.tot td{font-weight:700;border-top:2px solid var(--hair)}
.mono{font-family:var(--mono)}
.concl{border-radius:8px;padding:10px 12px;font-weight:600;font-size:13.5px}
.concl.ok{background:var(--agree-bg);color:var(--agree)} .concl.bad{background:var(--clash-bg);color:var(--clash)}
.completion-state{display:flex;justify-content:space-between;gap:12px;border-radius:8px;
  padding:10px 12px;margin-bottom:8px;font-size:13.5px;text-transform:none}
.completion-state.ready{background:var(--agree-bg);color:var(--agree)}
.completion-state.blocked{background:var(--tension-bg);color:var(--tension)}
.completion-state span{font-family:var(--mono);font-size:11.5px}
.refs{margin:0;padding-left:18px;font-size:13px;line-height:1.7}
</style>"""


def write_packet(packet: dict, path: str | Path) -> None:
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps(packet, indent=2, default=str), encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    from noesis.audit.engagement_view import build_engagement_view

    ap = argparse.ArgumentParser(prog="python -m noesis.audit.evidence_packet",
                                 description=__doc__)
    ap.add_argument("--apollo", action="store_true")
    ap.add_argument("--acl")
    ap.add_argument("--company", default="client")
    ap.add_argument("--fye", default="")
    from noesis.audit.engagement_ingest import _CLI_ROLES
    for flag in _CLI_ROLES:
        ap.add_argument(f"--{flag.replace('_', '-')}", metavar="CSV",
                        help=f"client {flag} CSV")
    ap.add_argument("--materiality", type=float, default=0.0)
    ap.add_argument("--workflow-state", default=str(_WORKFLOW),
                    help="persisted risk/control/scope/completion workflow state")
    ap.add_argument("--out", default=str(_STATE / "evidence_packet.json"))
    ap.add_argument("--workpaper", help="also write a human-readable HTML workpaper")
    args = ap.parse_args(argv)

    client_files = {
        role: getattr(args, flag)
        for flag, role in _CLI_ROLES.items() if getattr(args, flag)
    }
    if client_files and (args.apollo or args.acl):
        ap.error("client role CSVs cannot be combined with --apollo or --acl")
    report = build_engagement_view(
        acl=args.acl, apollo=args.apollo, client_files=client_files or None,
        company=args.company, fye=args.fye)
    packet = build_engagement_packet(
        report, materiality=args.materiality, workflow_path=args.workflow_state)
    write_packet(packet, args.out)
    print(f"evidence packet: {len(packet['findings'])} findings, seal "  # noqa: T201
          f"{packet['packet_seal'][:16]}… -> {args.out}")
    if args.workpaper:
        Path(args.workpaper).write_text(render_workpaper(packet), encoding="utf-8")
        print(f"workpaper -> {args.workpaper}")  # noqa: T201
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
