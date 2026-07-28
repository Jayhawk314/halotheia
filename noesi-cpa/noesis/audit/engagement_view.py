# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""engagement_view — render a UnifiedReport as the traditional audit-process file.

Phase 2 of the full-audit connection. The cross-engagement ledger (`ledger.py`)
browses raw receipts; this renders ONE engagement the way an auditor files it:
sections for risk assessment, controls, substantive testing (by cycle), completion,
and a first-class scope/refusal panel. It reuses the ledger's visual language and
renders server-side with pure-HTML ``<details>`` rows — no JS needed to expand a
finding to its sealed receipt, so the page is inert, self-contained, and testable.

It adds nothing to the findings: it reads the tagged verdicts a `UnifiedReport`
already produced and lays them out by phase x cycle x class.

    python -m noesis.audit.engagement_view            # Rockwood AP -> state/engagement_view.html
    python -m noesis.audit.engagement_view --apollo   # nine-cycle Apollo engagement
"""

from __future__ import annotations

from html import escape
import json
from pathlib import Path

from noesis.audit import trail
from noesis.audit import workflow
from noesis.audit.disposition import (
    STATUSES,
    apply_dispositions,
    load as load_dispositions,
    save as save_dispositions,
    set_disposition,
    summary_of_differences,
)
from noesis.audit.ledger import _STYLE
from noesis.audit.unified import AUDIT_PHASES

_STATE = Path(__file__).resolve().parent.parent.parent / "state"
_OUT = _STATE / "engagement_view.html"
_DISPO = _STATE / "dispositions.json"
_TRAIL = _STATE / "trail.jsonl"
_WORKFLOW = _STATE / "engagement_workflow.json"
_EVIDENCE = _STATE / "evidence"

_PHASE_LABEL = {
    "risk_assessment": "Risk assessment",
    "controls": "Controls",
    "substantive": "Substantive testing",
    "completion": "Completion",
    "scope": "Scope — refused / not concluded",
}
_PHASE_HINT = {
    "risk_assessment": "Screening signals that direct attention — advisory, not exceptions.",
    "controls": "Authorization and segregation-of-duties findings.",
    "substantive": "Recompute exceptions and full-population structural coherence, by cycle.",
    "completion": "Financial-statement-level analytics and wrap-up.",
    "scope": "Procedures the data could not support — stated, not hidden.",
}
# Class order within a cycle, and their colour var (reusing ledger verdict palette).
_CLASS_ORDER = ("exception", "structural", "control", "risk", "coherence_pass")
_CLASS_SV = {
    "exception": "--clash", "structural": "--orphan", "control": "--tension",
    "risk": "--tension", "coherence_pass": "--agree",
}
_CLASS_SVB = {
    "exception": "--clash-bg", "structural": "--orphan-bg", "control": "--tension-bg",
    "risk": "--tension-bg", "coherence_pass": "--agree-bg",
}


def _ev_val(val) -> str:
    """Render an evidence value, capping long lists so a batch can't bloat the page."""
    if isinstance(val, list) and len(val) > 12:
        head = json.dumps(val[:12], default=str)
        return f"{head[:-1]}, … ] ({len(val)} items total)"
    return val if isinstance(val, str) else json.dumps(val, default=str)


def _fmt(n) -> str:
    if isinstance(n, bool) or not isinstance(n, (int, float)):
        return "—" if n is None else escape(str(n))
    return f"{n:,.2f}" if isinstance(n, float) else f"{n:,}"


def _finding_id(company: str, v: dict) -> str:
    """Stable, parameter-independent identity a disposition sticks to (matches the
    studio's ``engagement|domain|key`` convention)."""
    key = " · ".join(str(x) for x in v.get("key", []))
    return f"{company}|{v['domain']}|{key}"


def _disposition_html(fid: str, current: dict) -> str:
    status = current.get("status", "undisposed")
    note = current.get("note", "")
    options = "".join(
        f'<option value="{s}"{" selected" if s == status else ""}>'
        f'{escape(s.replace("_", " "))}</option>'
        for s in STATUSES
    )
    return (
        f'<div class="disp" data-fid="{escape(fid)}">'
        f'<label>Disposition</label>'
        f'<select class="dsel">{options}</select>'
        f'<input class="dnote" placeholder="note (why)" value="{escape(note)}">'
        f'</div>'
    )


def _ranking_panel_html(ranking: dict | None) -> str:
    """The research queue ordered by believed dollars at risk (exposure x belief).

    Rendered in both the static and operable views (the order is
    materiality-independent). In the operable view the materiality input fills the
    Materiality column live and updates the aggregate split -- no re-audit, since
    only the exposure>=materiality flag moves. Ordering only: no new findings, and
    every row's receipt id already lives in its substantive finding below.
    """
    if not ranking or not ranking.get("ranked"):
        return ""
    body = []
    for i, r in enumerate(ranking["ranked"], 1):
        entity = r["entity"].replace("vendor:", "").replace("account:", "")
        proxy = (" ·proxy" if r.get("belief_source") == "single_detector_proxy"
                 else "")
        body.append(
            f'<tr data-exp="{r["exposure"]}">'
            f'<td class="rk">{i}</td><td class="ent">{escape(entity)}</td>'
            f'<td class="amt">{r["n_findings"]}</td>'
            f'<td class="amt">{r["exposure"]:,.2f}</td>'
            f'<td class="amt">{r["belief"]:.3f}<span class="bs">{proxy}</span></td>'
            f'<td class="amt risk">{r["risk_score"]:,.2f}</td>'
            f'<td class="matcell"></td></tr>'
        )
    stats = ranking.get("stats", {})
    agg = stats.get("aggregate_exposure", 0.0)
    n = stats.get("entities", 0)
    return (
        '<section class="rankwrap"><div class="rankhdr">'
        '<h2>Research queue — ranked by believed dollars at risk</h2>'
        '<p class="rhint">Exposure (Σ finding amounts, additive quantale) × '
        'structural belief (Dempster–Shafer fused, or a discounted single-detector '
        'proxy). Order is materiality-independent; set overall materiality below to '
        'flag individually material vendors.</p></div>'
        '<table class="ranktable" id="ranktable"><thead><tr>'
        '<th>#</th><th>Vendor</th><th class="amt">Findings</th>'
        '<th class="amt">Exposure&nbsp;$</th><th class="amt">Belief</th>'
        '<th class="amt">Risk&nbsp;$</th><th>Materiality</th></tr></thead>'
        f'<tbody>{"".join(body)}</tbody></table>'
        f'<div class="rankagg" id="rankagg">Aggregate exposure '
        f'<b>${agg:,.2f}</b> across {n} vendors</div></section>'
    )


def _row_html(item: dict, *, company: str = "", operable: bool = False,
              dispositions: dict | None = None) -> str:
    v = item["verdict"]
    tags = item["tags"]
    cls = tags["class"]
    sv, svb = _CLASS_SV.get(cls, "--ambig"), _CLASS_SVB.get(cls, "--ambig-bg")
    receipt = v.get("receipt_id", "")
    fid = _finding_id(company, v)
    current = (dispositions or {}).get(fid, {})
    dstatus = current.get("status", "undisposed")
    dbadge = (f'<span class="dbadge d-{dstatus}">{escape(dstatus.replace("_", " "))}</span>'
              if dstatus != "undisposed" else "")
    chips = dbadge + "".join(
        f'<span class="tag">{escape(str(t))}</span>'
        for t in (cls, tags["assertion"]) if t and t != "unspecified"
    )
    kv = "".join(
        f"<dt>{escape(k)}</dt><dd>{escape(str(val))}</dd>"
        for k, val in (
            ("verdict", v["verdict"]), ("policy", v["policy"]),
            ("sources", "  ⇄  ".join(v.get("sources", []))),
            ("score", _fmt(v.get("score"))),
            ("key", " · ".join(str(x) for x in v.get("key", []))),
        )
    )
    ev = {k: val for k, val in (v.get("evidence") or {}).items() if k != "parameters"}
    ev_html = ""
    if ev:
        rows = "".join(
            f"<tr><td>{escape(k)}</td><td>{escape(_ev_val(val))}</td></tr>"
            for k, val in ev.items()
        )
        ev_html = f'<div class="evgrid"><h4>Evidence</h4><table class="evtable"><tbody>{rows}</tbody></table></div>'
    # Risk and control findings have stage-specific assessments below. The
    # misstatement disposition vocabulary does not apply to them.
    disp_html = (_disposition_html(fid, current)
                 if operable and cls in ("exception", "structural") else "")
    return (
        f'<details class="row" style="--sv:var({sv});--svb:var({svb})">'
        f'<summary class="head">'
        f'<span class="pill">{escape(v["verdict"])}</span>'
        f'<span class="mid"><span class="reason">{escape(v.get("reason", ""))}</span>'
        f'<span class="meta">{chips}</span></span>'
        f'<span class="amt"><span class="s">{_fmt(v.get("score"))}</span>'
        f'<span class="seal">✓ {escape(receipt[:8])}</span></span>'
        f'</summary>'
        f'<div class="body">{disp_html}<dl class="kv">{kv}</dl>{ev_html}'
        f'<div class="receipt"><b>receipt</b> {escape(receipt)}</div></div>'
        f'</details>'
    )


# ── Stage model: the four audit stages + planning / forensic / scope tracks ──
# (id, rail glyph, label, one-line rail subtitle)
_STAGES = (
    ("planning", "0", "Planning & materiality", "Scope the work, set the threshold"),
    ("risk_assessment", "1", "Risk assessment", "Where could it be materially wrong?"),
    ("controls", "2", "Internal controls", "Do the controls work?"),
    ("substantive", "3", "Substantive testing", "Prove the numbers, whole-population"),
    ("completion", "4", "Completion & reporting", "Accumulate, evaluate, hand off"),
    ("forensic", "◆", "Forensic & fraud", "Concealment structure, not just error"),
    ("scope", "!", "Scope & refusals", "What we could not conclude"),
)
_CORE_STAGES = {"risk_assessment", "controls", "substantive", "completion"}
_LEAD = {
    "planning": "Scope the engagement and set materiality — the dollar threshold above which a "
        "misstatement could change a user's decision. It governs the whole file through reporting evaluation.",
    "risk_assessment": "Decide where the financial statements are most likely to be materially misstated, by "
        "account and assertion. Analytical and screening signals point the flashlight — advisory, not exceptions.",
    "controls": "Understand the controls the client relies on — segregation of duties and authorization — and "
        "judge whether reliance is supported. The auditor uses that conclusion to determine the substantive approach.",
    "substantive": "Gather the evidence that the numbers are right. noesi tests the whole population structurally, "
        "not a sample, then ranks the leftover research queue by the materiality you set.",
    "completion": "Evaluate the evidence as a whole. Accumulate unadjusted misstatements, resolve every workflow "
        "gate, and prepare the reporting evaluation. The system never issues the auditor's opinion.",
    "forensic": "A financial-statement audit is not a fraud investigation, but the same graph exposes concealment "
        "structure. These are leads for investigation — never accusations.",
    "scope": "An honest audit states plainly what it could not conclude. noesi records every scope limitation and "
        "seals it, rather than quietly dropping it.",
}
_TEACH = {
    "planning": ("Understand the entity and decide how large an error must be to matter.",
                 "Materiality calibrates effort and informs the auditor's reporting evaluation.",
                 "Overall materiality — performance and clearly-trivial derive from it."),
    "risk_assessment": ("Estimate the risk of material misstatement, by account and assertion.",
                        "You can't test everything equally; risk directs the substantive work.",
                        "Which cycles and assertions are higher-risk."),
    "controls": ("Understand and test the controls the client relies on.",
                 "Control risk sets how much substantive evidence you still need.",
                 "The control-risk assessment and any control-design finding."),
    "substantive": ("Tests of details and analytics to detect material misstatement, by assertion.",
                    "Full-population coverage means nothing hides in the un-sampled remainder.",
                    "Disposition each exception — cleared, or adjusted / unadjusted."),
    "completion": ("Summarize differences and verify that every required stage and procedure is supported.",
                   "The SAD is one input; risk, controls, scope and completion evidence also gate readiness.",
                   "Whether the engagement is ready for auditor evaluation and what reporting implications require consideration."),
    "forensic": ("Look for deliberate structure ordinary error would never produce.",
                 "Fraud hides across records and boundaries; structure is where it shows.",
                 "What to escalate to a forensic engagement, with a defensible trail."),
    "scope": ("Record every procedure the available data could not support.",
              "Undisclosed gaps are how audits fail; a stated limit is honest.",
              "Whether a scope limitation is significant enough to modify the opinion."),
}
_TEACH_K = ("What you're doing", "Why it matters", "What you decide")
_TEACH_CLS = ("what", "why", "do")

_FORENSIC_MECHANISMS = {
    "audit_yoneda_fingerprint_on_komposos_category",  # alias / shell / twin vendors
    "komposos_dempster_shafer_combine",               # fused per-entity concern
}


def _is_forensic(v: dict) -> bool:
    """A fraud-pattern finding (alias/shell, round-trip cycle, fused entity concern)."""
    ev = v.get("evidence") or {}
    mech = str(ev.get("mechanism", ""))
    return (mech in _FORENSIC_MECHANISMS or mech.startswith("directed_cycle")
            or str(v.get("policy", "")).endswith("structural_fusion_v1"))


def _stage_of(item: dict) -> str:
    """Route a tagged verdict to a UI stage; fraud-pattern findings split to forensic."""
    return "forensic" if _is_forensic(item["verdict"]) else item["tags"]["phase"]


def _triage_summary(report: dict) -> dict | None:
    """Cleared/research population split, read back from the sealed verdicts."""
    cleared = None
    for item in report["verdicts"]:
        ev = item["verdict"].get("evidence") or {}
        if ev.get("finding_class") == "COMPOSES":
            cleared = ev.get("cleared_count")
    research = sum(
        1 for item in report["verdicts"]
        if str(item["verdict"].get("policy", "")).endswith("structural_triage_v1")
        and item["verdict"]["verdict"] in ("ORPHAN", "CLASH")
    )
    if cleared is None and not research:
        return None
    cleared = int(cleared or 0)
    return {"cleared": cleared, "research": research, "population": cleared + research}


def _teach_html(stage: str) -> str:
    cells = "".join(
        f'<div class="{cls}"><div class="k">{escape(k)}</div><p>{escape(t)}</p></div>'
        for cls, k, t in zip(_TEACH_CLS, _TEACH_K, _TEACH[stage])
    )
    return f'<div class="teach">{cells}</div>'


def _cycle_groups_html(cycles: dict, *, company: str, operable: bool,
                       dispositions: dict | None) -> str:
    out = []
    for cycle, items in cycles.items():
        items.sort(key=lambda i: (
            _CLASS_ORDER.index(i["tags"]["class"])
            if i["tags"]["class"] in _CLASS_ORDER else len(_CLASS_ORDER),
            -(i["verdict"].get("score") or 0),
        ))
        rows = "".join(_row_html(i, company=company, operable=operable,
                                 dispositions=dispositions) for i in items)
        out.append(
            f'<div class="cyclegroup"><h3>{escape(cycle.replace("_", " "))} '
            f'<span class="ct">{len(items)}</span></h3>{rows}</div>'
        )
    return "".join(out)


def _scope_html(report: dict) -> str:
    refs = "".join(
        f'<div class="refrow"><div class="it">'
        f'{escape(str(r.get("procedure") or r.get("check") or r.get("item") or "refused"))}'
        f'<span class="tag">{escape(str(r.get("scope") or r.get("cycle") or "scope"))}</span></div>'
        f'<div class="wy">{escape(str(r.get("reason", "")))}</div></div>'
        for r in report["refusals"]
    )
    if not refs:
        refs = '<div class="refrow"><div class="wy">No procedures were refused.</div></div>'
    head = ('<div class="stamp2"><div class="eyebrow">Coverage</div>'
            '<b>Refused / Not Concluded</b></div>')
    return f'<div class="card">{head}{refs}</div>'


def _stage_extra(sid: str, report: dict) -> str:
    """Stage-specific panels beyond the plain cycle groups."""
    s = report["summary"]
    if sid == "planning":
        tiles = (
            '<div class="grid g3">'
            '<div class="stat v" style="--sv:var(--brass)"><div class="n" id="pMat">—</div>'
            '<div class="l">Overall materiality</div><div class="s">set it ↑ in the top bar</div></div>'
            '<div class="stat"><div class="n" id="pPerf">—</div>'
            '<div class="l">Performance materiality</div><div class="s">75% — a margin of safety</div></div>'
            '<div class="stat"><div class="n" id="pTriv">—</div>'
            '<div class="l">Clearly trivial</div><div class="s">5% — proposed posting threshold</div></div></div>'
        )
        scope = (
            '<div class="card"><div class="pad"><h3 style="padding:0">Engagement scope</h3>'
            f'<p class="desc" style="padding:6px 0 0">{s["verdicts"]} sealed verdicts across '
            f'{len(s["cycles"])} cycle(s); {len(report["refusals"])} procedure(s) refused '
            '(see Scope &amp; refusals). The whole population is ingested as one evidence graph.</p></div></div>'
        )
        source_rows = "".join(
            f'<tr><td>{escape(str(item.get("table", "")))}</td>'
            f'<td>{escape(str(item.get("source_file", "")))}</td>'
            f'<td class="mono">{escape(str(item.get("sha256", ""))[:16])}</td>'
            f'<td class="amt">{_fmt(item.get("rows_loaded"))}</td>'
            f'<td class="amt">{_fmt(item.get("control_total"))}</td></tr>'
            for item in report.get("source_files", [])
        )
        sources = (
            '<div class="card"><h3>Source-file lineage</h3>'
            '<p class="desc">Files supplied for this engagement, with ingestion counts, '
            'control totals and SHA-256 fingerprints.</p>'
            '<table class="ranktable"><thead><tr><th>Role</th><th>File</th>'
            '<th>SHA-256</th><th class="amt">Rows</th><th class="amt">Control total</th>'
            f'</tr></thead><tbody>{source_rows}</tbody></table></div>'
        ) if source_rows else ""
        workflow_panel = ('<section class="wfcard" id="planningWorkflow"></section>'
                          '<section class="wfcard" id="coverageWorkflow"></section>'
                          if report.get("_operable") else "")
        return tiles + scope + sources + workflow_panel
    if sid == "risk_assessment":
        return ('<section class="wfcard" id="riskWorkflow"></section>'
                if report.get("_operable") else "")
    if sid == "controls":
        return ('<section class="wfcard" id="controlsWorkflow"></section>'
                if report.get("_operable") else "")
    if sid == "substantive":
        out = ""
        tri = _triage_summary(report)
        if tri:
            pct = 100 * tri["cleared"] / tri["population"] if tri["population"] else 0
            out += (
                '<div class="card"><h3>Full-population structural triage</h3>'
                '<p class="desc">Categorical composition sorts every disbursement into '
                '&ldquo;the chain closes and coheres&rdquo; vs &ldquo;it doesn&rsquo;t&rdquo;.</p>'
                '<div class="split"><div class="cleared">'
                '<div class="eyebrow" style="color:var(--agree)">Cleared</div>'
                f'<div class="big">{tri["cleared"]:,}</div>'
                f'<div class="cap">chains close and cohere — {pct:.2f}% of the population</div>'
                '<div class="pseal">✓ sealed batch · one tamper-evident receipt</div></div>'
                '<div class="research"><div class="eyebrow" style="color:var(--tension)">Research</div>'
                f'<div class="big">{tri["research"]:,}</div>'
                '<div class="cap">chain breaks &amp; incoherences — only these need a human</div></div>'
                '</div></div>'
            )
        out += _ranking_panel_html(report.get("research_ranking"))
        return out
    if sid == "completion":
        return ('<section class="wfcard" id="completionWorkflow"></section>'
                '<section class="wfcard" id="reviewWorkflow"></section>'
                '<section class="sadwrap"><div class="sad" id="sad"></div></section>'
                if report.get("_operable") else "")
    if sid == "scope":
        workflow_panel = ('<section class="wfcard" id="scopeWorkflow"></section>'
                          if report.get("_operable") else "")
        return workflow_panel + _scope_html(report)
    return ""


def render_engagement(report: dict, *, embedded: bool = False,
                      operable: bool = False, dispositions: dict | None = None) -> str:
    s = report["summary"]
    company = report["company"]
    report = {**report, "_operable": operable}

    by_stage: dict[str, dict[str, list]] = {}
    for item in report["verdicts"]:
        by_stage.setdefault(_stage_of(item), {}) \
            .setdefault(item["tags"]["cycle"], []).append(item)

    # ── left rail: the process as a stepper ──
    def _rail_btn(sid, glyph, label, sub):
        cls = "step" + (f" track {sid}" if sid in ("forensic", "scope") else "")
        return (f'<button class="{cls}" data-stage="{sid}" type="button">'
                f'<span class="num">{escape(glyph)}</span><span class="lab">'
                f'<b>{escape(label)}</b><span>{escape(sub)}</span></span></button>')
    rail = (
        '<nav class="rail" aria-label="Audit stages">'
        '<div class="brand"><div class="bn">noesi</div>'
        '<div class="bt">the audit, as a process</div></div>'
        '<div class="railsec">Engagement</div>' + _rail_btn(*_STAGES[0])
        + '<div class="railsec">The four stages</div>'
        + "".join(_rail_btn(*st) for st in _STAGES[1:5])
        + '<div class="railline"></div><div class="railsec">Alongside</div>'
        + "".join(_rail_btn(*st) for st in _STAGES[5:]) + '</nav>'
    )

    # ── top bar ──
    cycles = ", ".join(escape(c.replace("_", " ")) for c in s["cycles"]) or "—"
    disposed = sum(
        1 for i in report["verdicts"]
        if (dispositions or {}).get(_finding_id(company, i["verdict"]), {}).get("status")
    ) if operable else 0
    matbox = (
        '<div class="matbox"><label for="materiality">Overall materiality</label>'
        '<input type="number" id="materiality" min="0" step="500" value="0" placeholder="$">'
        '<span class="cur">perf 75% · trivial 5%</span></div>'
    )
    concl_chip = ('<div class="concl pending" id="conclChip"><span class="cdot"></span>'
                  '<span id="conclTxt">set materiality</span></div>') if operable else ""
    trail_badge = (
        '<div class="trailbadge" id="trailbadge"><span class="tdot"></span>'
        f'<span id="trailtext">{disposed} disposed · chain intact</span></div>'
    ) if operable else ""
    topbar = (
        '<div class="topbar">'
        f'<div class="eng"><b>{escape(company)}</b><span>FYE {escape(report["fye"] or "n/a")} · '
        f'{s["verdicts"]} sealed verdicts · cycles: {cycles}</span></div>'
        f'{matbox}{concl_chip}{trail_badge}'
        '<button class="themetog" id="themetog" type="button">◐ Theme</button></div>'
    )

    # ── stage panels ──
    panels = []
    for sid, glyph, label, sub in _STAGES:
        extra = _stage_extra(sid, report)
        groups = "" if sid in ("planning", "scope") else _cycle_groups_html(
            by_stage.get(sid, {}), company=company, operable=operable,
            dispositions=dispositions)
        inner = extra + groups
        if not inner.strip():
            inner = ('<p class="emptystage">No findings were routed to this stage in '
                     'this engagement.</p>')
        ph = (f"stage {glyph}" if sid in _CORE_STAGES
              else "setup" if sid == "planning" else "alongside")
        panels.append(
            f'<section class="stage" data-stage="{sid}">'
            f'<div class="stagehd"><h1>{escape(label)}</h1><span class="ph">{escape(ph)}</span></div>'
            f'<p class="lead">{escape(_LEAD[sid])}</p>{_teach_html(sid)}{inner}</section>'
        )

    footer = (
        '<footer>Every finding is a canonical <b>noesis-seam-verdict-v1</b> receipt '
        '(content-addressed SHA-256 over its evidence), laid out as the audit process you '
        'work through: planning → risk assessment → controls → substantive → completion, '
        'with forensic leads and scope limitations kept first-class. Development data — '
        'no field labels, no accuracy claimed. Receipts are reproducible and tamper-evident, '
        'not signed or independently witnessed.</footer>'
    )
    body = (
        f"{_STYLE}{_EXTRA_STYLE}"
        f'<div class="app">{rail}<div class="main">{topbar}'
        f'<div class="canvas">{"".join(panels)}{footer}</div></div></div>'
        f'{_NAV_SCRIPT}{_DISPOSE_SCRIPT + _WORKFLOW_SCRIPT if operable else ""}'
    )
    if embedded:
        return body
    return (
        '<!doctype html>\n<html lang="en">\n<head>\n<meta charset="utf-8">\n'
        '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
        f'<title>Engagement — {escape(report["company"])} — noesi</title>\n</head>\n'
        f'<body>\n{body}\n</body>\n</html>\n'
    )


_EXTRA_STYLE = """<style>
/* ── stage shell ── */
.app{display:grid;grid-template-columns:290px 1fr;min-height:100vh;align-items:start}
.rail{border-right:1px solid var(--hair);background:var(--surface);padding:20px 16px;
  position:sticky;top:0;height:100vh;overflow-y:auto}
.brand{display:flex;flex-direction:column;gap:2px;margin:2px 6px 18px}
.brand .bn{font-size:20px;font-weight:700;letter-spacing:-.01em}
.brand .bt{font-size:11.5px;color:var(--muted)}
.railsec{font-size:10px;letter-spacing:.12em;text-transform:uppercase;color:var(--faint);
  font-weight:700;margin:16px 8px 7px}
.step{display:flex;gap:11px;align-items:flex-start;width:100%;text-align:left;cursor:pointer;
  background:transparent;border:0;border-radius:10px;padding:9px;color:var(--ink);font:inherit}
.step:hover{background:var(--surface-2)}
.step.on{background:var(--brass-soft)}
.step:focus-visible{outline:2px solid var(--brass);outline-offset:1px}
.step .num{flex:none;width:24px;height:24px;border-radius:50%;border:1.5px solid var(--hair);
  display:grid;place-items:center;font-family:var(--mono);font-size:11.5px;color:var(--muted);
  background:var(--surface);margin-top:1px}
.step.on .num,.step.done .num{border-color:var(--brass);color:var(--brass);font-weight:700}
.step.done .num{background:var(--brass-soft)}
.step .lab{display:flex;flex-direction:column;gap:1px}
.step .lab b{font-size:13.5px;font-weight:600;letter-spacing:-.005em}
.step .lab span{font-size:11px;color:var(--muted);line-height:1.35}
.step.on .lab span{color:var(--ink)}
.railline{height:1px;background:var(--hair);margin:14px 8px}
.track .num{border-radius:7px}
.track.forensic .num{border-color:var(--error);color:var(--error)}
.track.scope .num{border-color:var(--tension);color:var(--tension)}
.main{min-width:0;display:flex;flex-direction:column}
.topbar{position:sticky;top:0;z-index:5;display:flex;align-items:center;gap:14px;flex-wrap:wrap;
  padding:13px 30px;background:color-mix(in srgb,var(--ground) 88%,transparent);
  backdrop-filter:blur(8px);border-bottom:1px solid var(--hair)}
.eng{display:flex;flex-direction:column;gap:1px;margin-right:auto;min-width:0}
.eng b{font-size:15px;font-weight:700}
.eng span{font-size:11.5px;color:var(--muted)}
.matbox{display:flex;align-items:center;gap:9px;background:var(--surface);border:1px solid var(--hair);
  border-radius:10px;padding:6px 10px;box-shadow:var(--shadow)}
.matbox label{font-size:10px;letter-spacing:.06em;text-transform:uppercase;color:var(--muted)}
.matbox .cur{font-family:var(--mono);font-size:11px;color:var(--faint)}
.matbox input{font:inherit;font-family:var(--mono);font-size:13px;width:96px;color:var(--ink);
  background:var(--surface-2);border:1px solid var(--hair);border-radius:7px;padding:5px 7px}
.matbox input:focus{outline:2px solid var(--brass);outline-offset:1px}
.concl{display:flex;align-items:center;gap:8px;border-radius:10px;padding:7px 12px;font-size:12.5px;
  font-weight:600;border:1px solid currentColor}
.concl .cdot{width:9px;height:9px;border-radius:50%;background:currentColor}
.concl.ok{color:var(--agree);background:var(--agree-bg)}
.concl.bad{color:var(--clash);background:var(--clash-bg)}
.concl.pending{color:var(--muted);background:var(--surface-2)}
.themetog{border:1px solid var(--hair);background:var(--surface);color:var(--muted);border-radius:9px;
  padding:7px 11px;cursor:pointer;font:inherit;font-size:13px}
.themetog:hover{color:var(--ink);border-color:var(--brass)}
.canvas{padding:24px 30px 54px;max-width:1080px;width:100%}
.stage{display:none}
.stage.on{display:block;animation:fade .26s ease}
@keyframes fade{from{opacity:0;transform:translateY(6px)}to{opacity:1;transform:none}}
@media (prefers-reduced-motion:reduce){.stage.on{animation:none}}
.stagehd{display:flex;align-items:baseline;gap:13px;flex-wrap:wrap}
.stagehd h1{font-size:27px;font-weight:700;letter-spacing:-.02em;margin:0}
.stagehd .ph{font-size:11px;color:var(--faint);font-family:var(--mono)}
.lead{color:var(--muted);font-size:14.5px;margin:4px 0 18px;max-width:66ch}
.teach{display:grid;grid-template-columns:repeat(3,1fr);gap:1px;background:var(--hair);
  border:1px solid var(--hair);border-radius:13px;overflow:hidden;margin-bottom:20px}
.teach>div{background:var(--surface);padding:14px 15px}
.teach .k{font-size:10px;letter-spacing:.08em;text-transform:uppercase;font-weight:700;margin-bottom:5px}
.teach .what .k{color:var(--brass)} .teach .why .k{color:var(--orphan)} .teach .do .k{color:var(--agree)}
.teach p{margin:0;font-size:12.5px}
@media(max-width:820px){.teach{grid-template-columns:1fr}.app{grid-template-columns:1fr}
  .rail{position:static;height:auto;border-right:0;border-bottom:1px solid var(--hair)}}
.card{background:var(--surface);border:1px solid var(--hair);border-radius:13px;box-shadow:var(--shadow);
  margin-bottom:18px;overflow:hidden}
.card>h3{font-size:13px;padding:14px 16px 0;margin:0;letter-spacing:-.01em}
.card>.desc{font-size:12px;color:var(--muted);padding:2px 16px 0;margin:0}
.card .pad{padding:14px 16px}
.grid{display:grid;gap:14px;margin-bottom:18px}
.grid.g3{grid-template-columns:repeat(3,1fr)}
@media(max-width:760px){.grid.g3{grid-template-columns:1fr}}
.stat .s{font-size:11.5px;color:var(--faint);margin-top:4px}
.split{display:grid;grid-template-columns:1fr 1fr;border:1px solid var(--hair);border-radius:12px;
  overflow:hidden;margin:0 16px 16px}
.split>div{padding:16px 18px}
.split .cleared{background:var(--agree-bg)} .split .research{background:var(--tension-bg)}
.split .big{font-family:var(--mono);font-size:29px;font-weight:700;letter-spacing:-.02em;margin-top:2px}
.split .cleared .big{color:var(--agree)} .split .research .big{color:var(--tension)}
.split .cap{font-size:12px;margin-top:3px;opacity:.85}
.pseal{display:inline-flex;font-family:var(--mono);font-size:11px;color:var(--muted);margin-top:8px;
  border:1px solid var(--hair);background:var(--surface);border-radius:6px;padding:3px 7px}
@media(max-width:600px){.split{grid-template-columns:1fr}}
.emptystage{color:var(--faint);font-size:13px;background:var(--surface-2);border:1px dashed var(--hair);
  border-radius:10px;padding:16px}
.refrow{display:flex;gap:12px;flex-wrap:wrap;padding:11px 16px;border-bottom:1px solid var(--hair)}
.refrow:last-child{border-bottom:0}
.refrow .it{font-size:13px;font-weight:600;min-width:220px}
.refrow .wy{font-size:12.5px;color:var(--muted);flex:1}
.refrow .tag{display:inline-block;font-size:10px;font-family:var(--mono);color:var(--muted);
  background:var(--surface-2);border:1px solid var(--hair);border-radius:5px;padding:1px 6px;margin-left:7px}
.stamp2{display:flex;align-items:baseline;gap:10px;padding:14px 16px;border-bottom:1px solid var(--hair)}
.stamp2 b{font-size:15px}
/* ── carried from the prior view ── */
.cyclegroup{margin:10px 0}
.cyclegroup h3{font-size:12px;letter-spacing:.05em;text-transform:uppercase;color:var(--brass);
  margin:0 0 6px;display:flex;align-items:center;gap:8px}
.cyclegroup h3 .ct{font-family:var(--mono);color:var(--muted);background:var(--surface-2);
  border:1px solid var(--hair);border-radius:5px;padding:0 6px;font-size:11px}
details.row{margin-bottom:7px}
details.row > summary{list-style:none;cursor:pointer}
details.row > summary::-webkit-details-marker{display:none}
details.row[open]{border-left-width:5px}
.trailbadge{display:flex;align-items:center;gap:7px;font-size:12px;font-family:var(--mono);
  color:var(--muted);background:var(--surface);border:1px solid var(--hair);
  border-radius:8px;padding:7px 11px;box-shadow:var(--shadow)}
.trailbadge .tdot{width:8px;height:8px;border-radius:50%;background:var(--agree)}
.trailbadge.broken .tdot{background:var(--clash)}
.disp{display:flex;align-items:center;gap:9px;margin-bottom:11px;flex-wrap:wrap}
.disp label{font-size:11px;letter-spacing:.05em;text-transform:uppercase;color:var(--muted)}
.disp select,.disp .dnote{font:inherit;font-size:13px;color:var(--ink);background:var(--surface);
  border:1px solid var(--hair);border-radius:7px;padding:5px 8px}
.disp .dnote{flex:1;min-width:160px;font-family:var(--mono);font-size:12px}
.disp select:focus,.disp .dnote:focus{outline:2px solid var(--brass);outline-offset:1px}
.dbadge{font-size:10px;font-weight:700;letter-spacing:.04em;text-transform:uppercase;border-radius:5px;
  padding:2px 6px;border:1px solid currentColor}
.d-cleared{color:var(--agree)} .d-unadjusted{color:var(--clash)} .d-adjusted{color:var(--orphan)}
.d-waived{color:var(--ambig)} .d-follow_up{color:var(--tension)}
.sadwrap{background:var(--surface);border:1px solid var(--hair);border-radius:12px;
  box-shadow:var(--shadow);margin-bottom:18px;overflow:hidden}
.sadctl{display:flex;align-items:center;gap:12px;flex-wrap:wrap;padding:13px 16px;border-bottom:1px solid var(--hair)}
.sadctl label{font-size:11px;letter-spacing:.05em;text-transform:uppercase;color:var(--muted)}
.sadctl input{font:inherit;font-size:14px;font-family:var(--mono);color:var(--ink);background:var(--surface-2);
  border:1px solid var(--hair);border-radius:8px;padding:7px 9px;width:150px}
.sadctl input:focus{outline:2px solid var(--brass);outline-offset:1px}
.sadctl .mhint{font-size:11.5px;color:var(--faint)}
.sad h2{font-size:15px;margin:0}
.sad .sadhead{display:flex;justify-content:space-between;align-items:baseline;gap:14px;flex-wrap:wrap;
  padding:13px 16px 9px}
.sad .thresh{font-size:12px;color:var(--muted);font-family:var(--mono)}
.sad .thresh b{color:var(--ink)}
.sadtable{width:100%;border-collapse:collapse;font-size:13px;padding:0 16px}
.sad .sadbody{padding:0 16px 12px}
.sadtable th{text-align:left;font-size:10.5px;letter-spacing:.06em;text-transform:uppercase;color:var(--faint);
  font-weight:600;padding:6px 8px;border-bottom:1px solid var(--hair)}
.sadtable td{padding:6px 8px;border-bottom:1px solid var(--hair);vertical-align:top}
.sadtable td.amt{text-align:right;font-family:var(--mono);font-variant-numeric:tabular-nums;white-space:nowrap}
.sadtable .totalrow td{font-weight:700;border-top:2px solid var(--hair);border-bottom:0}
.sad .concl{margin:12px 16px 14px;border-radius:9px;padding:11px 13px;font-size:13.5px;font-weight:600}
.sad .concl.ok{background:var(--agree-bg);color:var(--agree)}
.sad .concl.bad{background:var(--clash-bg);color:var(--clash)}
.sad .concl.pending{background:var(--surface-2);color:var(--muted)}
.sad .prog{font-size:12px;color:var(--faint);padding:0 16px 13px}
.sad .empty{padding:16px;color:var(--faint)}
.rankwrap{background:var(--surface);border:1px solid var(--hair);border-radius:12px;
  box-shadow:var(--shadow);margin-bottom:18px;overflow:hidden}
.rankhdr{padding:13px 16px 5px}
.rankhdr h2{font-size:15px;margin:0}
.rhint{margin:3px 0 0;font-size:11.5px;color:var(--faint)}
.ranktable{width:100%;border-collapse:collapse;font-size:13px}
.ranktable th{text-align:left;font-size:10.5px;letter-spacing:.06em;text-transform:uppercase;
  color:var(--faint);font-weight:600;padding:8px 14px;border-bottom:1px solid var(--hair)}
.ranktable th.amt{text-align:right}
.ranktable td{padding:7px 14px;border-bottom:1px solid var(--hair)}
.ranktable td.amt{text-align:right;font-family:var(--mono);font-variant-numeric:tabular-nums;white-space:nowrap}
.ranktable td.risk{font-weight:700;color:var(--ink)}
.ranktable td.rk{color:var(--muted);font-family:var(--mono);width:1%}
.ranktable td.ent{font-family:var(--mono);font-size:12px}
.ranktable .bs{color:var(--faint);font-size:10px}
.ranktable tr:last-child td{border-bottom:0}
.matbadge{font-size:10px;font-weight:700;letter-spacing:.04em;text-transform:uppercase;border-radius:5px;
  padding:2px 6px;border:1px solid currentColor}
.matbadge.mat{color:var(--clash)} .matbadge.immat{color:var(--muted)}
.rankagg{padding:10px 16px;font-size:12.5px;color:var(--muted);border-top:1px solid var(--hair)}
.rankagg b{color:var(--ink);font-family:var(--mono)}
.wfcard{background:var(--surface);border:1px solid var(--hair);border-radius:12px;
  box-shadow:var(--shadow);margin-bottom:18px;overflow:hidden}
.wfh{display:flex;justify-content:space-between;gap:12px;align-items:center;flex-wrap:wrap;
  padding:13px 16px;border-bottom:1px solid var(--hair)}
.wfh h2{font-size:15px;margin:0}.wfh p{font-size:11.5px;color:var(--muted);margin:2px 0 0}
.wfbody{padding:14px 16px}.wfgrid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px}
.wffield{display:flex;flex-direction:column;gap:5px}.wffield.wide{grid-column:1/-1}
.wffield label,.wfrow .k{font-size:10.5px;letter-spacing:.05em;text-transform:uppercase;color:var(--muted)}
.wffield input,.wffield textarea,.wffield select,.wfrow input,.wfrow textarea,.wfrow select{
  font:inherit;font-size:12.5px;color:var(--ink);background:var(--surface-2);border:1px solid var(--hair);
  border-radius:7px;padding:6px 8px}.wffield textarea,.wfrow textarea{min-height:54px;resize:vertical}
.wfrow{padding:12px 16px;border-bottom:1px solid var(--hair)}.wfrow:last-child{border-bottom:0}
.wfrow .reason{font-size:13px;font-weight:600;margin-bottom:8px}.wfrow .meta{font-size:11px;color:var(--muted);margin-bottom:9px}
.wfcontrols{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:8px}.wfcontrols .wide{grid-column:1/-1}
.wfbutton{font:inherit;font-size:12px;font-weight:600;color:var(--ink);background:var(--brass-soft);
  border:1px solid var(--brass);border-radius:7px;padding:6px 10px;cursor:pointer}
.wfbutton:hover{filter:brightness(.97)}.wfstatus{font-size:11.5px;font-family:var(--mono);color:var(--muted)}
.wfchecks{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:8px}
.wfcheck{display:flex;gap:8px;align-items:flex-start;padding:8px;border:1px solid var(--hair);
  border-radius:8px;background:var(--surface-2);font-size:12.5px}.wfcheck input{margin-top:2px}
.readiness{padding:13px 16px;border-bottom:1px solid var(--hair)}
.readiness.ok{background:var(--agree-bg);color:var(--agree)}.readiness.blocked{background:var(--tension-bg);color:var(--tension)}
.readiness b{display:block;font-size:14px}.readiness span{font-size:12px}.blockers{margin:10px 0 0;padding-left:18px;font-size:12px}
@media(max-width:700px){.wfgrid,.wfcontrols,.wfchecks{grid-template-columns:1fr}.wffield.wide,.wfcontrols .wide{grid-column:auto}}
</style>"""

_NAV_SCRIPT = """<script>
/* Always on (static or operable): stage navigation, theme, and the client-side
   materiality through-line -- planning tiles + research-queue material flags.
   These need no server, so the published static page stays interactive. */
(function(){
  const $=s=>document.querySelector(s), $$=s=>[...document.querySelectorAll(s)];
  const steps=$$('.step'), stages=$$('.stage');
  const order=['risk_assessment','controls','substantive','completion'];
  function show(id){
    steps.forEach(s=>s.classList.toggle('on',s.dataset.stage===id));
    stages.forEach(s=>s.classList.toggle('on',s.dataset.stage===id));
  }
  steps.forEach(s=>s.addEventListener('click',()=>show(s.dataset.stage)));

  const matEl=$('#materiality'), rankTable=$('#ranktable'), rankAgg=$('#rankagg');
  const money=n=>'$'+Math.round(n).toLocaleString();
  const money2=n=>'$'+n.toLocaleString(undefined,{minimumFractionDigits:2,maximumFractionDigits:2});
  function tiles(){const M=matEl?parseFloat(matEl.value)||0:0;
    const set=(id,v)=>{const e=$('#'+id);if(e)e.textContent=v;};
    set('pMat',M?money(M):'—');set('pPerf',M?money(M*0.75):'—');set('pTriv',M?money(M*0.05):'—');}
  function ranks(){if(!rankTable||!matEl)return;const M=parseFloat(matEl.value)||0;
    let agg=0,n=0,nMat=0,immat=0;
    rankTable.querySelectorAll('tbody tr').forEach(tr=>{
      const exp=parseFloat(tr.getAttribute('data-exp'))||0;agg+=exp;n++;
      const c=tr.querySelector('.matcell');c.innerHTML='';
      if(M>0){const mat=exp>=M;const b=document.createElement('span');
        b.className='matbadge '+(mat?'mat':'immat');b.textContent=mat?'material':'immaterial alone';
        c.appendChild(b);if(mat)nMat++;else immat+=exp;}});
    if(rankAgg)rankAgg.innerHTML='Aggregate exposure <b>'+money2(agg)+'</b> across '+n+' vendors'+
      (M>0?(' · <b>'+nMat+'</b> individually material · immaterial-in-isolation aggregate <b>'+
      money2(immat)+'</b> → flows to the SAD'):'');}
  if(matEl)matEl.addEventListener('input',()=>{tiles();ranks();});

  const root=document.documentElement, tt=$('#themetog');
  if(tt)tt.addEventListener('click',()=>{
    const cur=root.getAttribute('data-theme')||(matchMedia('(prefers-color-scheme:dark)').matches?'dark':'light');
    root.setAttribute('data-theme',cur==='dark'?'light':'dark');});

  show('planning');tiles();ranks();
})();
</script>"""

_DISPOSE_SCRIPT = """<script>
/* Operable only: real Summary of Audit Differences + conclusion chip via /api/sad,
   and disposition posts sealed into the hash-chained trail. */
(function(){
  const badge=document.getElementById('trailbadge');
  const text=document.getElementById('trailtext');
  const sadBox=document.getElementById('sad');
  const matEl=document.getElementById('materiality');
  const chip=document.getElementById('conclChip');
  const chipTxt=document.getElementById('conclTxt');
  const money=n=>'$'+Math.round(n).toLocaleString();
  const elt=(t,c,txt)=>{const e=document.createElement(t);if(c)e.className=c;if(txt!=null)e.textContent=txt;return e;};

  function setTrail(tr){if(!badge||!tr)return;const ok=tr.ok;badge.classList.toggle('broken',!ok);
    text.textContent=(tr.entries||0)+' decisions · '+(ok?'chain intact':'CHAIN BROKEN at '+tr.broken_at);}

  function setChip(conclusion){if(!chip)return;
    if(!conclusion){chip.className='concl pending';chipTxt.textContent='completion not ready';}
    else if(conclusion==='immaterial'){chip.className='concl ok';chipTxt.textContent='differences immaterial';}
    else{chip.className='concl bad';chipTxt.textContent='misstatements material';}}

  async function refreshSAD(){
    if(!sadBox)return;
    const M=parseFloat(matEl.value)||0;
    let s;try{s=await (await fetch('/api/sad?materiality='+encodeURIComponent(M))).json();}catch(e){return;}
    sadBox.innerHTML='';
    const head=elt('div','sadhead');
    head.appendChild(elt('h2',null,'Summary of Audit Differences'));
    const th=elt('div','thresh');
    th.innerHTML=M?('Materiality <b>'+money(s.overall_materiality)+'</b> · Performance <b>'+
      money(s.performance_materiality)+'</b> · Clearly trivial <b>'+money(s.clearly_trivial)+'</b>')
      :'Set overall materiality to reach a conclusion.';
    head.appendChild(th);sadBox.appendChild(head);
    const bodyEl=elt('div','sadbody');
    if(!s.unadjusted.length){bodyEl.appendChild(elt('div','empty',
      'No unadjusted misstatements. Set a dollar exception to “unadjusted” to accumulate it here.'));}
    else{
      const t=elt('table','sadtable');
      t.innerHTML='<thead><tr><th>Unadjusted misstatement</th><th>Account</th>'+
        '<th style="text-align:right">Amount</th></tr></thead>';
      const tb=elt('tbody');
      s.unadjusted.forEach(x=>{const tr=elt('tr');tr.appendChild(elt('td',null,x.reason));
        tr.appendChild(elt('td',null,String(x.account)));tr.appendChild(elt('td','amt',money(x.amount)));tb.appendChild(tr);});
      const tr=elt('tr','totalrow');tr.appendChild(elt('td',null,'Aggregate unadjusted'));
      tr.appendChild(elt('td',null,''));tr.appendChild(elt('td','amt',money(s.total_unadjusted)));tb.appendChild(tr);
      t.appendChild(tb);bodyEl.appendChild(t);
    }
    sadBox.appendChild(bodyEl);
    const c=elt('div','concl '+(s.conclusion==='immaterial'?'ok':s.conclusion==='material'?'bad':'pending'));
    c.textContent=!M?'Set overall materiality to evaluate the differences.'
      :!s.conclusion?(s.open_count+' candidate misstatement(s) remain open; completion is blocked.')
      :s.conclusion==='immaterial'?'Aggregate unadjusted '+money(s.total_unadjusted)+' is below materiality '+
        money(s.overall_materiality)+' — SAD evaluation only; completion gates still apply.'
      :'Aggregate unadjusted '+money(s.total_unadjusted)+' meets or exceeds materiality '+
        money(s.overall_materiality)+' — propose adjustment and evaluate reporting implications.';
    sadBox.appendChild(c);
    const p=elt('div','prog');p.textContent=s.candidates+' candidate misstatements · '+s.disposed+
      ' disposed · '+s.undisposed+' undisposed · '+s.review_open_count+' total substantive review item(s) open'+
      (s.adjusted_count?' · '+s.adjusted_count+' to be adjusted by client':'');
    sadBox.appendChild(p);
    // Completion readiness owns the header chip. A SAD result alone cannot complete an audit.
  }

  async function post(fid,status,note){
    try{const out=await (await fetch('/api/dispose',{method:'POST',
        headers:{'Content-Type':'application/json'},
        body:JSON.stringify({finding_id:fid,status:status,note:note})})).json();
      setTrail(out.trail);refreshSAD();
      window.dispatchEvent(new Event('workflow-refresh'));
    }catch(e){if(text)text.textContent='could not record — is the server running?';}
  }
  document.querySelectorAll('.disp').forEach(function(d){
    const fid=d.getAttribute('data-fid');
    const sel=d.querySelector('.dsel');const note=d.querySelector('.dnote');
    const send=()=>post(fid,sel.value,note.value);
    sel.addEventListener('change',send);note.addEventListener('change',send);
  });
  if(matEl)matEl.addEventListener('input',refreshSAD);
  (async()=>{try{setTrail((await (await fetch('/api/state')).json()).trail);}catch(e){}})();
  refreshSAD();
})();
</script>"""

_WORKFLOW_SCRIPT = """<script>
/* Stage-specific human judgments. Every save is persisted and appended to the
   same hash-chained trail as finding dispositions. */
(function(){
  const $=s=>document.querySelector(s);
  const el=(t,c,txt)=>{const e=document.createElement(t);if(c)e.className=c;if(txt!=null)e.textContent=txt;return e;};
  const opts=(values,current)=>{const s=el('select');values.forEach(v=>{const o=el('option',null,v.replaceAll('_',' '));
    o.value=v;o.selected=v===current;s.appendChild(o);});return s;};
  const input=(value,placeholder)=>{const e=el('input');e.value=value||'';e.placeholder=placeholder||'';return e;};
  const area=(value,placeholder)=>{const e=el('textarea');e.value=value||'';e.placeholder=placeholder||'';return e;};
  const field=(label,control,wide)=>{const w=el('div','wffield'+(wide?' wide':''));w.appendChild(el('label',null,label));w.appendChild(control);return w;};
  const button=(label,fn)=>{const b=el('button','wfbutton',label);b.type='button';b.addEventListener('click',fn);return b;};
  const header=(title,hint)=>{const h=el('div','wfh'),a=el('div');a.appendChild(el('h2',null,title));a.appendChild(el('p',null,hint));h.appendChild(a);return h;};
  const uid=kind=>kind+'|'+(globalThis.crypto&&crypto.randomUUID?crypto.randomUUID():(Date.now()+'-'+Math.random().toString(16).slice(2)));
  async function hashFiles(fileList){const out=[];for(const file of Array.from(fileList||[])){
    if(!globalThis.crypto||!crypto.subtle)throw new Error('Browser SHA-256 support is required to attach evidence.');
    const digest=await crypto.subtle.digest('SHA-256',await file.arrayBuffer());
    const sha=Array.from(new Uint8Array(digest)).map(b=>b.toString(16).padStart(2,'0')).join('');
    out.push({name:file.name,size:file.size,sha256:sha,media_type:file.type||''});}return out;}
  async function uploadEvidence(requestId,fileList){const out=[];for(const file of Array.from(fileList||[])){
    if(file.size>25*1024*1024)throw new Error('Each evidence file must be 25 MB or smaller.');
    const bytes=new Uint8Array(await file.arrayBuffer());let binary='';
    for(let i=0;i<bytes.length;i+=32768)binary+=String.fromCharCode(...bytes.subarray(i,i+32768));
    const r=await fetch('/api/evidence',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({
      request_id:requestId,name:file.name,media_type:file.type||'',content_base64:btoa(binary)})});
    if(!r.ok)throw new Error((await r.json()).error||'evidence upload failed');out.push(await r.json());}return out;}
  const procedurePicker=current=>{const s=el('select');s.multiple=true;s.size=Math.min(7,Math.max(3,(DATA.procedures||[]).length));
    const chosen=new Set(current||[]);(DATA.procedures||[]).forEach(p=>{const o=el('option',null,p.name+' ['+(p.effective_status||p.status)+']');
      o.value=p.procedure_id;o.selected=chosen.has(p.procedure_id);s.appendChild(o);});return s;};
  const selectedValues=s=>Array.from(s.selectedOptions).map(o=>o.value);
  let DATA=null, loading=false;

  async function post(section,key,values){
    const r=await fetch('/api/workflow',{method:'POST',headers:{'Content-Type':'application/json'},
      body:JSON.stringify({section:section,key:key,values:values})});
    if(!r.ok)throw new Error((await r.json()).error||'workflow save failed');
    DATA=await r.json();render();
  }
  async function disposeFinding(findingId,status,note){const r=await fetch('/api/dispose',{method:'POST',headers:{'Content-Type':'application/json'},
      body:JSON.stringify({finding_id:findingId,status:status,note:note})});
    if(!r.ok)throw new Error('finding disposition failed');await load();}
  function stageEditor(container,stage,title){
    const cur=DATA.stages[stage]||{}, body=el('div','wfbody'), grid=el('div','wfgrid');
    const status=opts(['not_started','in_progress','complete'],cur.status||'not_started');
    const note=area(cur.note,'Document the overall stage conclusion and remaining work.');
    grid.appendChild(field('Stage status',status));grid.appendChild(field('Conclusion / rationale',note,true));
    grid.appendChild(button('Save stage conclusion',()=>post('stage',stage,{status:status.value,note:note.value})));
    body.appendChild(grid);container.appendChild(header(title,'The stage is complete only when the human conclusion and every routed item are assessed.'));
    container.appendChild(body);
  }
  function renderPlanning(){const box=$('#planningWorkflow');if(!box)return;box.innerHTML='';
    box.appendChild(header('Planning decision','Persist the threshold, its basis, and why it is appropriate.'));
    const body=el('div','wfbody'),grid=el('div','wfgrid'),m=DATA.materiality||{};
    const basis=input(m.basis,'e.g. 5% of normalized pre-tax income');
    const rationale=area(m.rationale,'Benchmark, normalization, users considered, and judgment.');
    grid.appendChild(field('Materiality basis',basis));grid.appendChild(field('Rationale',rationale,true));
    grid.appendChild(button('Save planning decision',()=>post('materiality','',{amount:parseFloat($('#materiality').value)||0,
      basis:basis.value,rationale:rationale.value})));
    body.appendChild(grid);box.appendChild(body);
  }
  function renderCoverage(){const box=$('#coverageWorkflow');if(!box)return;box.innerHTML='';
    const summary=DATA.procedure_summary||{};box.appendChild(header('Procedure coverage',
      (summary.executable||0)+' executable · '+(summary.partial||0)+' partial · '+(summary.blocked||0)+' blocked · '+(summary.not_selected||0)+' not selected'));
    (DATA.procedures||[]).forEach(p=>{const row=el('div','wfrow'),status=p.effective_status||p.status;row.appendChild(el('div','reason',p.name));
      const missing=[...(p.missing_roles||[]).map(x=>'dataset '+x),...Object.entries(p.missing_fields||{}).flatMap(([r,fs])=>fs.map(f=>r+'.'+f)),...(p.missing_policies||[]).map(x=>'policy '+x)];
      row.appendChild(el('div','meta',p.cycle+' · '+p.assertions.join(', ')+' · '+status+(p.population!=null?' · population '+p.population:'')+(missing.length?' · missing '+missing.join(', '):'')));
      const c=el('div','wfcontrols'),selected=el('input');selected.type='checkbox';selected.checked=!!p.selected;const lab=el('label','wfcheck');lab.appendChild(selected);lab.appendChild(el('span',null,'Selected for this engagement'));
      const rationale=area(p.selection_rationale,'Required when a procedure is not selected.');c.appendChild(lab);c.appendChild(field('Selection rationale',rationale,true));
      c.appendChild(button('Save procedure decision',()=>post('procedure',p.procedure_id,{selected:selected.checked,rationale:rationale.value})));row.appendChild(c);box.appendChild(row);});
    const requests=DATA.evidence_requests||[];if(requests.length){box.appendChild(header('Evidence requests','Request, receive, validate, and independently review evidence before it can support a procedure.'));
      requests.forEach(q=>{const cur=q.current||{},row=el('div','wfrow');row.appendChild(el('div','reason',q.kind+': '+q.item));
        row.appendChild(el('div','meta',(q.fulfilled?'FULFILLED':'OPEN')+' · '+(q.status||'open').replaceAll('_',' ')+' · unlocks '+q.unlocks.join(', ')));const c=el('div','wfcontrols');
        const status=opts(['open','requested','received','validated','rejected','superseded'],cur.status||'open'),owner=input(cur.owner||q.owner,'responsible person'),due=input(cur.due_date,'YYYY-MM-DD');
        const note=area(cur.note,'Request correspondence, policy response, or receipt note.');const files=el('input');files.type='file';files.multiple=true;
        const policyValue=input(cur.policy_value,'approved policy value');
        const prepared=input(cur.prepared_by,'preparer identity'),validation=area(cur.validation_note,'How completeness, period, source, and required fields were validated.');
        const review=opts(['not_reviewed','approved','changes_requested'],cur.review_status||'not_reviewed'),reviewer=input(cur.reviewed_by,'reviewer identity'),reviewNote=area(cur.review_note,'Independent review conclusion.');
        c.appendChild(field('Lifecycle status',status));c.appendChild(field('Owner',owner));c.appendChild(field('Due date',due));c.appendChild(field('Request / receipt note',note,true));
        if(q.kind==='policy')c.appendChild(field('Policy value used by the procedure',policyValue));
        c.appendChild(field('Upload evidence into the local engagement store',files,true));
        if((cur.evidence||[]).length)c.appendChild(el('div','meta',cur.evidence.map(x=>x.name+' · '+x.sha256.slice(0,12)+' · '+x.size+' bytes').join(' | ')));
        c.appendChild(field('Prepared / validated by',prepared));c.appendChild(field('Validation work performed',validation,true));c.appendChild(field('Review result',review));c.appendChild(field('Reviewed by',reviewer));c.appendChild(field('Review note',reviewNote,true));
        c.appendChild(button('Save evidence request',async()=>{const uploaded=files.files.length?await uploadEvidence(q.request_id,files.files):[];
          await post('evidence_request',q.request_id,{status:status.value,owner:owner.value,due_date:due.value,note:note.value,evidence:[...(cur.evidence||[]),...uploaded],policy_value:policyValue.value,prepared_by:prepared.value,validation_note:validation.value,review_status:review.value,reviewed_by:reviewer.value,review_note:reviewNote.value});}));
        row.appendChild(c);box.appendChild(row);});}
    const runs=DATA.procedure_runs||[];if(runs.length){box.appendChild(header('Procedure runs','Deterministic runs over approved evidence. Exceptions still require auditor disposition and each run requires review.'));
      runs.forEach(run=>{const row=el('div','wfrow');row.appendChild(el('div','reason',run.name));row.appendChild(el('div','meta',run.status+' · '+run.run_id.slice(0,20)+' · population '+(run.summary.population||0)+' · exceptions '+(run.summary.exceptions||0)+(run.error?' · '+run.error:'')));
        const c=el('div','wfcontrols');(run.findings||[]).forEach(f=>{const card=el('div','wfrow');card.appendChild(el('div','reason',(f.verdict.verdict||'finding')+': '+f.verdict.reason));card.appendChild(el('div','meta','receipt '+f.receipt_id.slice(0,16)));
          const ds=opts(['undisposed','cleared','unadjusted','adjusted','waived','follow_up'],(f.disposition||{}).status||'undisposed'),dn=area((f.disposition||{}).note,'Auditor conclusion on this exception');card.appendChild(field('Disposition',ds));card.appendChild(field('Conclusion',dn,true));card.appendChild(button('Save finding disposition',()=>disposeFinding(f.finding_id,ds.value,dn.value)));c.appendChild(card);});
        const review=opts(['not_reviewed','approved','changes_requested'],run.review_status||'not_reviewed'),reviewer=input(run.reviewed_by,'reviewer identity'),reviewNote=area(run.review_note,'Review the population, inputs, exceptions, and conclusion.');
        c.appendChild(field('Run review',review));c.appendChild(field('Reviewed by',reviewer));c.appendChild(field('Review note',reviewNote,true));c.appendChild(button('Save run review',()=>post('procedure_run',run.procedure_id,{review_status:review.value,reviewed_by:reviewer.value,review_note:reviewNote.value})));
        const rerunBy=input('','requester identity'),rerunReason=area('','Why a new immutable run is required.');c.appendChild(field('Rerun requested by',rerunBy));c.appendChild(field('Rerun reason',rerunReason,true));c.appendChild(button('Create superseding run',()=>post('procedure_rerun',run.procedure_id,{requested_by:rerunBy.value,reason:rerunReason.value})));
        row.appendChild(c);box.appendChild(row);});}
  }
  function renderRisks(){const box=$('#riskWorkflow');if(!box)return;box.innerHTML='';stageEditor(box,'risk_assessment','Risk assessment conclusion');
    const add=el('div','wfrow'),ag=el('div','wfcontrols'),title=input('','Describe the auditor-identified risk'),cycle=input('','cycle / account'),assertion=input('','assertion');
    add.appendChild(el('div','reason','Add auditor-identified risk'));ag.appendChild(field('Risk',title,true));ag.appendChild(field('Cycle / account',cycle));ag.appendChild(field('Assertion',assertion));
    ag.appendChild(button('Add risk',()=>post('risk',uid('manual-risk'),{manual:true,title:title.value,cycle:cycle.value,assertion:assertion.value,
      level:'unassessed',response:'',note:'',procedure_ids:[],archived:false})));add.appendChild(ag);box.appendChild(add);
    if(!DATA.risks.length){box.appendChild(el('div','wfrow','No automated or auditor-created risk items yet. The stage conclusion still requires human judgment.'));return;}
    DATA.risks.forEach(r=>{const row=el('div','wfrow'),cur=r.current||{};row.appendChild(el('div','reason',r.reason));
      row.appendChild(el('div','meta',r.cycle+' · '+r.assertion+' · '+r.verdict));const c=el('div','wfcontrols');
      const level=opts(['unassessed','low','moderate','high','significant'],cur.level||'unassessed');
      const response=area(cur.response,'Planned audit response; required for high/significant risks.');
      const procedures=procedurePicker(cur.procedure_ids||[]);
      const note=area(cur.note,'Assessment rationale.');let manualFields={};
      if(r.manual){const mt=input(cur.title,r.reason),mc=input(cur.cycle,r.cycle),ma=input(cur.assertion,r.assertion);manualFields={title:mt,cycle:mc,assertion:ma};
        c.appendChild(field('Risk description',mt,true));c.appendChild(field('Cycle / account',mc));c.appendChild(field('Assertion',ma));}
      c.appendChild(field('Risk level',level));c.appendChild(field('Assessment rationale',note));c.appendChild(field('Planned response',response,true));
      c.appendChild(field('Linked audit procedures',procedures,true));
      const values=archived=>({level:level.value,response:response.value,note:note.value,manual:!!r.manual,
        title:r.manual?manualFields.title.value:cur.title,cycle:r.manual?manualFields.cycle.value:cur.cycle,
        assertion:r.manual?manualFields.assertion.value:cur.assertion,procedure_ids:selectedValues(procedures),archived:!!archived});
      c.appendChild(button('Save risk assessment',()=>post('risk',r.id,values(false))));if(r.manual)c.appendChild(button('Archive risk',()=>post('risk',r.id,values(true))));
      row.appendChild(c);box.appendChild(row);});
  }
  function renderControls(){const box=$('#controlsWorkflow');if(!box)return;box.innerHTML='';stageEditor(box,'controls','Controls conclusion');
    const add=el('div','wfrow'),ag=el('div','wfcontrols'),title=input('','Describe the control'),objective=area('','Control objective and risk addressed'),cycle=input('','cycle / process');
    add.appendChild(el('div','reason','Add auditor-identified control'));ag.appendChild(field('Control',title,true));ag.appendChild(field('Objective',objective,true));ag.appendChild(field('Cycle / process',cycle));
    ag.appendChild(button('Add control',()=>post('control',uid('manual-control'),{manual:true,title:title.value,objective:objective.value,cycle:cycle.value,
      assertion:'authorization',design:'unassessed',implementation:'unassessed',operating_effectiveness:'not_tested',reliance:false,note:'',archived:false})));
    add.appendChild(ag);box.appendChild(add);
    if(!DATA.controls.length){box.appendChild(el('div','wfrow','No automated or auditor-created control items yet. Document the control approach before completing the stage.'));return;}
    DATA.controls.forEach(r=>{const row=el('div','wfrow'),cur=r.current||{};row.appendChild(el('div','reason',r.reason));
      row.appendChild(el('div','meta',r.cycle+' · '+r.assertion+' · '+r.verdict));const c=el('div','wfcontrols');
      const design=opts(['unassessed','effective','deficient','not_applicable'],cur.design||'unassessed');
      const impl=opts(['unassessed','implemented','not_implemented','not_applicable'],cur.implementation||'unassessed');
      const op=opts(['not_tested','effective','ineffective','not_applicable'],cur.operating_effectiveness||'not_tested');
      const reliance=el('input');reliance.type='checkbox';reliance.checked=!!cur.reliance;
      const rel=el('label','wfcheck');rel.appendChild(reliance);rel.appendChild(el('span',null,'Rely on this control to modify substantive work'));
      const note=area(cur.note,'Evidence tested, exceptions, compensating controls, and conclusion.');let manualFields={};
      if(r.manual){const mt=input(cur.title,r.reason),mo=area(cur.objective,'Control objective and risk addressed'),mc=input(cur.cycle,r.cycle);manualFields={title:mt,objective:mo,cycle:mc};
        c.appendChild(field('Control description',mt,true));c.appendChild(field('Objective',mo,true));c.appendChild(field('Cycle / process',mc));}
      c.appendChild(field('Design',design));c.appendChild(field('Implementation',impl));c.appendChild(field('Operating effectiveness',op));c.appendChild(rel);
      const values=archived=>({design:design.value,implementation:impl.value,operating_effectiveness:op.value,reliance:reliance.checked,note:note.value,
        manual:!!r.manual,title:r.manual?manualFields.title.value:cur.title,objective:r.manual?manualFields.objective.value:cur.objective,
        cycle:r.manual?manualFields.cycle.value:cur.cycle,assertion:cur.assertion||r.assertion,archived:!!archived});
      c.appendChild(field('Control conclusion',note,true));c.appendChild(button('Save control assessment',()=>post('control',r.id,values(false))));
      if(r.manual)c.appendChild(button('Archive control',()=>post('control',r.id,values(true))));
      row.appendChild(c);box.appendChild(row);});
  }
  function renderScope(){const box=$('#scopeWorkflow');if(!box)return;box.innerHTML='';box.appendChild(header('Scope decisions','Resolve the evidence gap or identify it as a scope limitation.'));
    if(!DATA.scope.length){box.appendChild(el('div','wfrow','No procedures were refused.'));return;}
    DATA.scope.forEach(r=>{const row=el('div','wfrow'),cur=r.current||{};row.appendChild(el('div','reason',r.procedure));
      row.appendChild(el('div','meta',r.cycle+' · '+r.reason));const c=el('div','wfcontrols');
      const status=opts(['unresolved','resolved','scope_limitation'],cur.status||'unresolved');const note=area(cur.note,'Alternative procedure, evidence obtained, or effect of limitation.');
      c.appendChild(field('Resolution',status));c.appendChild(field('Conclusion',note));c.appendChild(button('Save scope decision',()=>post('scope',r.id,{status:status.value,note:note.value})));
      row.appendChild(c);box.appendChild(row);});
  }
  const checkLabels={final_analytical_review:'Final analytical review',subsequent_events:'Subsequent-events procedures',
    going_concern:'Going-concern evaluation',management_representations:'Management representations',
    evidence_sufficiency:'Sufficient appropriate evidence evaluated',engagement_review:'Engagement review / sign-off'};
  function renderCompletion(){const box=$('#completionWorkflow');if(!box)return;box.innerHTML='';
    const rd=DATA.readiness, r=el('div','readiness '+(rd.ready?'ok':'blocked'));
    r.appendChild(el('b',null,rd.ready?'Ready for auditor evaluation':'Completion blocked'));
    r.appendChild(el('span',null,rd.ready?rd.report_implication.replaceAll('_',' '):rd.blockers.length+' blocking condition(s) remain'));
    if(rd.blockers.length){const ul=el('ul','blockers');rd.blockers.forEach(b=>ul.appendChild(el('li',null,b.code.replaceAll('_',' ').toLowerCase()+' ('+b.count+')')));r.appendChild(ul);}
    box.appendChild(r);box.appendChild(header('Completion procedures','The system will not reach readiness until every required procedure is confirmed.'));
    const body=el('div','wfbody'),checks=el('div','wfchecks');DATA.completion_checks.forEach(name=>{const cur=DATA.completion[name]||{},row=el('div','wfrow'),c=el('div','wfcontrols');
      const lab=el('label','wfcheck'),cb=el('input');cb.type='checkbox';cb.checked=!!cur.done;lab.appendChild(cb);lab.appendChild(el('span',null,checkLabels[name]||name.replaceAll('_',' ')));
      const note=area(cur.note,'Workpaper reference and conclusion; required when complete.'),files=el('input');files.type='file';files.multiple=true;
      c.appendChild(lab);c.appendChild(field('Workpaper reference / conclusion',note,true));c.appendChild(field('Attach local evidence (hashed, not uploaded)',files,true));
      if((cur.evidence||[]).length)c.appendChild(el('div','meta',cur.evidence.map(x=>x.name+' · '+x.sha256.slice(0,12)).join(' | ')));
      c.appendChild(button('Save completion procedure',async()=>{const evidence=files.files.length?await hashFiles(files.files):(cur.evidence||[]);
        await post('completion',name,{done:cb.checked,note:note.value,evidence:evidence});}));row.appendChild(c);checks.appendChild(row);});body.appendChild(checks);box.appendChild(body);
    const chip=$('#conclChip'),txt=$('#conclTxt');if(chip&&txt){chip.className='concl '+(rd.ready?'ok':'pending');txt.textContent=rd.ready?'ready for auditor evaluation':'completion blocked';}
  }
  function renderReview(){const box=$('#reviewWorkflow');if(!box)return;box.innerHTML='';const team=DATA.team||{},lock=DATA.workpaper_lock||{status:'unlocked'};
    box.appendChild(header('Engagement review controls','Assign separate people, approve extraction and transformation, then lock the completed workpaper to its sealed snapshot.'));
    const trow=el('div','wfrow'),tc=el('div','wfcontrols'),preparer=input(team.preparer,'engagement preparer'),reviewer=input(team.reviewer,'engagement reviewer'),partner=input(team.engagement_partner,'engagement partner (optional)');
    trow.appendChild(el('div','reason','Engagement team'));tc.appendChild(field('Preparer',preparer));tc.appendChild(field('Reviewer',reviewer));tc.appendChild(field('Engagement partner',partner));tc.appendChild(button('Save team assignments',()=>post('team','',{preparer:preparer.value,reviewer:reviewer.value,engagement_partner:partner.value})));trow.appendChild(tc);box.appendChild(trow);
    if(DATA.field_intake){const fi=DATA.field_intake,a=fi.authorship||{},frow=el('div','wfrow');frow.appendChild(el('div','reason','Independent field intake: '+(a.organization||'unknown organization')+' — '+(a.prepared_by||'unknown preparer')));frow.appendChild(el('div','meta',((fi.verified_files||[]).length)+' file(s) hash-verified at intake · declared external to noesi · manifest '+(fi.manifest_path||'')));box.appendChild(frow);}
    (DATA.data_sources||[]).forEach(source=>{const cur=source.current||{},row=el('div','wfrow'),c=el('div','wfcontrols');row.appendChild(el('div','reason',source.role+': '+source.source_file));row.appendChild(el('div','meta',(source.sha256||'').slice(0,16)+' · '+source.fingerprint_kind+' · '+(source.rows==null?'unknown':source.rows)+' rows'));
      const extraction=opts(['pending','approved','changes_requested'],cur.extraction_result||'pending'),transformation=opts(['pending','approved','changes_requested','not_applicable'],cur.transformation_result||(source.requires_transformation_approval?'pending':'not_applicable'));
      const prepared=input(cur.prepared_by||team.preparer,'preparer'),reviewed=input(cur.reviewed_by||team.reviewer,'reviewer'),enote=area(cur.extraction_note,'Source, period, completeness and control-total work.'),tnote=area(cur.transformation_note,'Column mapping, coercion and excluded-field review.');
      c.appendChild(field('Extraction review',extraction));c.appendChild(field('Transformation review',transformation));c.appendChild(field('Prepared by',prepared));c.appendChild(field('Reviewed by',reviewed));c.appendChild(field('Extraction conclusion',enote,true));c.appendChild(field('Transformation conclusion',tnote,true));
      c.appendChild(button('Save data approval',()=>post('data_approval',source.source_id,{extraction_result:extraction.value,transformation_result:transformation.value,prepared_by:prepared.value,reviewed_by:reviewed.value,extraction_note:enote.value,transformation_note:tnote.value})));row.appendChild(c);box.appendChild(row);});
    const lrow=el('div','wfrow'),lc=el('div','wfcontrols');lrow.appendChild(el('div','reason','Workpaper '+lock.status));lrow.appendChild(el('div','meta',lock.status==='locked'?'snapshot '+lock.snapshot_hash+' · locked by '+lock.locked_by:'Changes remain permitted'+(lock.supersedes_snapshot_hash?' · supersedes '+lock.supersedes_snapshot_hash:'')));
    if(lock.status==='locked'){const who=input(team.reviewer||team.engagement_partner,'assigned reviewer / partner'),why=area('','Reason the sealed workpaper must be reopened');lc.appendChild(field('Unlocked by',who));lc.appendChild(field('Unlock reason',why,true));lc.appendChild(button('Unlock and supersede snapshot',()=>post('workpaper_lock','',{action:'unlock',unlocked_by:who.value,reason:why.value})));}
    else{const who=input(team.reviewer||team.engagement_partner,'assigned reviewer / partner'),why=area('','Final review conclusion and reason for locking');lc.appendChild(field('Locked by',who));lc.appendChild(field('Lock reason',why,true));lc.appendChild(button('Lock ready workpaper',()=>post('workpaper_lock','',{action:'lock',locked_by:who.value,reason:why.value})));}
    lrow.appendChild(lc);box.appendChild(lrow);
  }
  function renderRail(){const by={planning:(DATA.materiality.amount||0)>0,risk_assessment:DATA.stages.risk_assessment.status==='complete'&&!DATA.readiness.blockers.some(b=>b.code.includes('RISK')),
      controls:DATA.stages.controls.status==='complete'&&!DATA.readiness.blockers.some(b=>b.code.startsWith('CONTROL')),substantive:DATA.sad.review_open_count===0,
      scope:!DATA.readiness.blockers.some(b=>b.code==='SCOPE_ITEMS_UNRESOLVED'),completion:DATA.readiness.ready};
    document.querySelectorAll('.step').forEach(s=>s.classList.toggle('done',!!by[s.dataset.stage]));
  }
  function render(){renderPlanning();renderCoverage();renderRisks();renderControls();renderScope();renderCompletion();renderReview();renderRail();}
  async function load(){if(loading)return;loading=true;try{DATA=await (await fetch('/api/workflow')).json();
      const m=$('#materiality');if(m&&document.activeElement!==m&&parseFloat(m.value)!==Number(DATA.materiality.amount||0)){m.value=DATA.materiality.amount||0;m.dispatchEvent(new Event('input'));}
      render();}finally{loading=false;}}
  const m=$('#materiality');if(m)m.addEventListener('change',()=>{if(!DATA)return;post('materiality','',{amount:parseFloat(m.value)||0,
    basis:DATA.materiality.basis||'',rationale:DATA.materiality.rationale||''});});
  window.addEventListener('workflow-refresh',load);load();
})();
</script>"""


def _ingested_engagement_report(engagement, *, company: str, fye: str) -> dict:
    from noesis.audit.engagement_ingest import ingestion_role_coverage
    from noesis.audit.unified import unified_ap_audit

    unified = unified_ap_audit(engagement.tables, company=company, fye=fye)
    role_coverage = ingestion_role_coverage(engagement)
    unified.refusals.extend(role_coverage["refused"])
    report = unified.to_dict()
    report["_tables"] = engagement.tables
    report["source_files"] = engagement.manifest()["files"]
    report["input_coverage"] = role_coverage
    return report


def build_client_engagement_view(files: dict[str, str], *, company: str = "client",
                                 fye: str = "") -> dict:
    """Ingest real client role CSVs and run them through the operable UI report."""
    from noesis.audit.engagement_ingest import ingest_engagement

    engagement = ingest_engagement(files, company=company, fye=fye)
    return _ingested_engagement_report(engagement, company=company, fye=fye)


def build_field_engagement_view(manifest_path: str | Path) -> dict:
    """Serve ONLY the hash-verified files named by an externally authored manifest.

    Fail-closed: any validation failure (authorship, hash mismatch, missing role
    metadata) raises before a report exists, so nothing unverified can be served.
    """
    from noesis.audit.field_intake import serializable_result, validate_manifest

    result = validate_manifest(manifest_path)
    company = str(result["engagement"]["company"])
    fye = str(result["engagement"]["fye"])
    report = _ingested_engagement_report(
        result["engagement_object"], company=company, fye=fye)
    report["field_intake"] = serializable_result(result)
    return report


def build_engagement_view(*, acl: str | None = None, apollo: bool = False,
                          client_files: dict[str, str] | None = None,
                          company: str = "client", fye: str = "",
                          manifest: str | None = None) -> dict:
    from noesis.audit.unified import unified_ap_audit, unified_cycle_audit
    if manifest:
        if acl or apollo or client_files:
            raise ValueError(
                "--manifest cannot be combined with --acl, --apollo, or client role files")
        return build_field_engagement_view(manifest)
    if client_files:
        if acl or apollo:
            raise ValueError("client role files cannot be combined with --acl or --apollo")
        return build_client_engagement_view(client_files, company=company, fye=fye)
    if apollo:
        from noesis.audit.reconstruct import build_apollo
        return unified_cycle_audit(build_apollo()).to_dict()
    from noesis.audit.rockwood import read_tables
    path = acl or ("data/external/audit/acl_sample/extracted/"
                   "ACL_Rockwood/ACL_Rockwood.ACL")
    tables = read_tables(path)
    report = unified_ap_audit(tables, company="Rockwood").to_dict()
    report["_tables"] = tables
    return report


# ── Operability: dispositions recorded to the tamper-evident trail ──────────

def dispose(finding_id: str, status: str, note: str = "", *,
            dispo_path: str | Path = _DISPO, trail_path: str | Path = _TRAIL,
            actor: str = "engagement_view") -> dict:
    """Record one finding's disposition: persist it and seal it into the trail.

    Reuses the same disposition store and hash-chained trail the studio writes, so
    a judgment made here is the same defensible record — who concluded what, when.
    """
    dispositions = load_dispositions(dispo_path)
    set_disposition(dispositions, finding_id, status, note)  # validates status
    save_dispositions(dispo_path, dispositions)
    trail.append(trail_path, {"finding_id": finding_id, "status": status, "note": note},
                 actor=actor)
    return {"ok": True, "trail": trail.verify(trail_path)}


def engagement_state(*, dispo_path: str | Path = _DISPO,
                     trail_path: str | Path = _TRAIL) -> dict:
    """Current dispositions plus the trail's integrity check."""
    return {"dispositions": load_dispositions(dispo_path),
            "trail": trail.verify(trail_path)}


def _sad_rows(report: dict, dispositions: dict) -> list[dict]:
    """Flatten the report's verdicts into the row shape the SAD aggregator reads."""
    company = report["company"]
    rows = []
    for item in report["verdicts"]:
        v = item["verdict"]
        rows.append({
            "engagement": company,
            "domain": v["domain"],
            "key": " · ".join(str(x) for x in v.get("key", [])),
            "verdict": v["verdict"],
            "score": v.get("score"),
            "reason": v.get("reason", ""),
            "evidence": v.get("evidence", {}),
            "audit_class": item.get("tags", {}).get("class"),
        })
    return apply_dispositions(rows, dispositions)


def sad(report: dict, materiality: float, *,
        dispo_path: str | Path = _DISPO) -> dict:
    """The Summary of Audit Differences for this engagement at ``materiality``.

    Reuses the studio's tested ``summary_of_differences``: dollar exceptions
    (CLASH/ORPHAN) are candidate misstatements; only those the auditor dispositions
    ``unadjusted`` accumulate and are weighed against materiality to a conclusion.
    """
    rows = _sad_rows(report, load_dispositions(dispo_path))
    return summary_of_differences(rows, materiality=materiality)


def workflow_snapshot(report: dict, *, state_path: str | Path = _WORKFLOW,
                      dispo_path: str | Path = _DISPO,
                      trail_path: str | Path = _TRAIL,
                      evidence_dir: str | Path = _EVIDENCE) -> dict:
    """Current stage decisions plus fail-closed engagement readiness."""
    state = workflow.load(state_path)
    engagement = workflow.get_engagement(state, report)
    from noesis.audit.procedure_execution import merge_run_findings
    from noesis.audit.review import overlay_run_reviews, source_register
    reviewed_runs = overlay_run_reviews(
        engagement.get("procedure_runs", {}),
        engagement.get("procedure_run_reviews", {}))
    effective_report = merge_run_findings(report, engagement)
    materiality = float(engagement.get("materiality", {}).get("amount") or 0)
    sad_result = sad(effective_report, materiality, dispo_path=dispo_path)
    trail_status = trail.verify(trail_path)

    def finding_payload(item: dict, section: str) -> dict:
        v = item["verdict"]
        fid = _finding_id(report["company"], v)
        return {
            "id": fid,
            "reason": v.get("reason", ""),
            "cycle": item.get("tags", {}).get("cycle", "unassigned"),
            "assertion": item.get("tags", {}).get("assertion", "unspecified"),
            "verdict": v.get("verdict"),
            "manual": False,
            "current": engagement.get(section, {}).get(fid, {}),
        }

    risks = [finding_payload(item, "risks") for item in effective_report["verdicts"]
             if item.get("tags", {}).get("phase") == "risk_assessment"]
    controls = [finding_payload(item, "controls") for item in effective_report["verdicts"]
                if item.get("tags", {}).get("phase") == "controls"]
    risk_ids = {item["id"] for item in risks}
    for fid, current in engagement.get("risks", {}).items():
        if not current.get("manual") or current.get("archived") or fid in risk_ids:
            continue
        risks.append({
            "id": fid, "reason": current.get("title", "Auditor-identified risk"),
            "cycle": current.get("cycle", "unassigned"),
            "assertion": current.get("assertion", "unspecified"),
            "verdict": "HUMAN", "manual": True, "current": current,
        })
    control_ids = {item["id"] for item in controls}
    for fid, current in engagement.get("controls", {}).items():
        if not current.get("manual") or current.get("archived") or fid in control_ids:
            continue
        controls.append({
            "id": fid,
            "reason": current.get("title", "Auditor-identified control"),
            "cycle": current.get("cycle", "unassigned"),
            "assertion": current.get("assertion", "authorization"),
            "verdict": "HUMAN", "manual": True, "current": current,
        })
    scope = []
    for item in report.get("refusals", []):
        sid = workflow.scope_id(item)
        scope.append({
            "id": sid,
            "procedure": item.get("procedure") or item.get("check")
                         or item.get("item") or "refused procedure",
            "cycle": item.get("cycle") or item.get("scope") or "unassigned",
            "reason": item.get("reason", ""),
            "current": engagement.get("scope", {}).get(sid, {}),
        })

    from noesis.audit.procedures import (
        apply_evidence_lifecycle,
        apply_run_results,
        apply_selections,
    )
    procedure_coverage = apply_selections(
        report.get("procedure_coverage") or {
            "procedures": [], "summary": {}, "evidence_requests": [],
            "inventory": {},
        }, engagement.get("procedures", {}))
    procedure_coverage = apply_evidence_lifecycle(
        procedure_coverage, engagement.get("evidence_requests", {}))
    procedure_coverage = apply_run_results(
        procedure_coverage, reviewed_runs)
    review_sources = source_register(report, engagement)
    ready = workflow.readiness(
        effective_report, engagement, sad_result, trail_status,
        procedure_coverage=procedure_coverage, review_sources=review_sources)
    procedure_runs = []
    dispositions = load_dispositions(dispo_path)
    for run in reviewed_runs.values():
        value = json.loads(json.dumps(run))
        for item in value.get("findings", []):
            item["finding_id"] = _finding_id(report["company"], item["verdict"])
            item["disposition"] = dispositions.get(
                item["finding_id"], {"status": "undisposed", "note": ""})
        procedure_runs.append(value)
    run_history = {}
    reviews = engagement.get("procedure_run_reviews", {})
    for procedure_id, records in engagement.get("procedure_run_history", {}).items():
        keyed = {record.get("run_id", str(index)): record
                 for index, record in enumerate(records)}
        run_history[procedure_id] = list(overlay_run_reviews(keyed, reviews).values())
    return {
        "engagement_id": workflow.engagement_id(report),
        "materiality": engagement["materiality"],
        "stages": engagement["stages"],
        "risks": risks,
        "controls": controls,
        "procedures": procedure_coverage.get("procedures", []),
        "procedure_runs": procedure_runs,
        "procedure_run_history": run_history,
        "procedure_summary": procedure_coverage.get("summary", {}),
        "evidence_requests": procedure_coverage.get("evidence_requests", []),
        "evidence_request_summary": procedure_coverage.get("request_summary", {}),
        "open_evidence_requests": procedure_coverage.get(
            "open_evidence_requests", []),
        "team": engagement.get("team", {}),
        "data_sources": review_sources,
        "workpaper_lock": engagement.get("workpaper_lock", {"status": "unlocked"}),
        "lock_history": engagement.get("lock_history", []),
        "scope": scope,
        "completion": engagement["completion"],
        "completion_checks": list(workflow.COMPLETION_CHECKS),
        "sad": sad_result,
        "readiness": ready,
        "trail": trail_status,
        "source_files": report.get("source_files", []),
        "field_intake": report.get("field_intake"),
    }


def update_workflow_decision(report: dict, section: str, key: str, values: dict, *,
                             state_path: str | Path = _WORKFLOW,
                             dispo_path: str | Path = _DISPO,
                             trail_path: str | Path = _TRAIL,
                             evidence_dir: str | Path = _EVIDENCE) -> dict:
    values = dict(values)
    if section == "workpaper_lock" and values.get("action") == "lock":
        before = workflow_snapshot(
            report, state_path=state_path, dispo_path=dispo_path,
            trail_path=trail_path, evidence_dir=evidence_dir)
        if not before["readiness"]["ready"]:
            raise ValueError("workpaper can be locked only after completion readiness")
        from noesis.audit.review import snapshot_hash
        values["snapshot_hash"] = snapshot_hash(before)
    engagement = workflow.update(report, section, key, values, state_path=state_path,
                                 trail_path=trail_path)
    if section in ("evidence_request", "procedure_rerun"):
        from noesis.audit.procedure_execution import execute_ready_procedures
        previous = dict(engagement.get("procedure_runs", {}))
        runs = execute_ready_procedures(report, engagement, evidence_dir)
        if runs != previous:
            state = workflow.load(state_path)
            persisted = workflow.get_engagement(state, report)
            persisted["procedure_runs"] = runs
            history = persisted.setdefault("procedure_run_history", {})
            for procedure_id, run in runs.items():
                records = history.setdefault(procedure_id, [])
                if not any(item.get("run_id") == run.get("run_id") for item in records):
                    records.append(json.loads(json.dumps(run)))
            workflow.save(state_path, state)
            for procedure_id, run in runs.items():
                if previous.get(procedure_id, {}).get("run_id") == run.get("run_id"):
                    continue
                trail.append(trail_path, {
                    "engagement_id": workflow.engagement_id(report),
                    "workflow_section": "procedure_execution",
                    "workflow_key": procedure_id,
                    "values": {
                        "run_id": run.get("run_id"), "status": run.get("status"),
                        "engine_version": run.get("engine_version"),
                        "policy_version": run.get("policy_version"),
                        "summary": run.get("summary"),
                        "input_hashes": [item.get("sha256") for item in run.get("inputs", [])
                                         if item.get("sha256")],
                        "receipt_ids": [item.get("receipt_id")
                                        for item in run.get("findings", [])],
                        "error": run.get("error", ""),
                    },
                }, actor="procedure_executor")
    return workflow_snapshot(report, state_path=state_path, dispo_path=dispo_path,
                             trail_path=trail_path, evidence_dir=evidence_dir)


def store_evidence_upload(report: dict, request_id: str, name: str,
                          media_type: str, content_base64: str, *,
                          evidence_dir: str | Path = _EVIDENCE,
                          trail_path: str | Path = _TRAIL,
                          actor: str = "engagement_view") -> dict:
    """Store one local evidence file, verify its digest, and record its lineage."""
    import base64
    import binascii
    import hashlib
    import re
    from datetime import datetime, timezone

    request_ids = {
        item.get("request_id")
        for item in (report.get("procedure_coverage") or {}).get(
            "evidence_requests", [])
    }
    if request_id not in request_ids:
        raise ValueError("unknown evidence request")
    if not isinstance(content_base64, str) or len(content_base64) > 35_000_000:
        raise ValueError("evidence upload exceeds the 25 MB local limit")
    try:
        content = base64.b64decode(content_base64, validate=True)
    except (ValueError, binascii.Error) as exc:
        raise ValueError("invalid base64 evidence content") from exc
    if not content:
        raise ValueError("evidence file is empty")
    if len(content) > 25 * 1024 * 1024:
        raise ValueError("evidence upload exceeds the 25 MB local limit")
    safe_name = re.sub(r"[^A-Za-z0-9._-]+", "_", Path(name).name).strip("._")
    safe_name = safe_name[:180] or "evidence"
    digest = hashlib.sha256(content).hexdigest()
    eid_hash = hashlib.sha256(
        workflow.engagement_id(report).encode("utf-8")).hexdigest()[:20]
    folder = Path(evidence_dir) / eid_hash
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / f"{digest[:20]}_{safe_name}"
    if target.exists() and target.read_bytes() != content:
        raise ValueError("evidence storage collision")
    if not target.exists():
        target.write_bytes(content)
    uploaded_at = datetime.now(timezone.utc).isoformat()
    metadata = {
        "name": safe_name,
        "size": len(content),
        "sha256": digest,
        "media_type": str(media_type or "")[:200],
        "stored_path": target.relative_to(Path(evidence_dir)).as_posix(),
        "uploaded_at": uploaded_at,
    }
    trail.append(trail_path, {
        "engagement_id": workflow.engagement_id(report),
        "workflow_section": "evidence_upload",
        "workflow_key": request_id,
        "values": metadata,
    }, actor=actor)
    return metadata


def make_handler(report: dict, dispo_path: str | Path = _DISPO,
                 trail_path: str | Path = _TRAIL,
                 workflow_path: str | Path = _WORKFLOW,
                 evidence_dir: str | Path = _EVIDENCE):
    """Build the request handler class (extracted so the HTTP layer is testable)."""
    import json as _json
    from http.server import BaseHTTPRequestHandler
    from urllib.parse import parse_qs, urlparse

    class _Handler(BaseHTTPRequestHandler):
        def log_message(self, *_):  # quiet console
            pass

        def _send(self, code, body, ctype):
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            path = urlparse(self.path).path
            if path in ("/", "/index.html"):
                html = render_engagement(
                    report, operable=True,
                    dispositions=load_dispositions(dispo_path))
                self._send(200, html.encode("utf-8"), "text/html; charset=utf-8")
            elif path == "/api/state":
                payload = _json.dumps(engagement_state(
                    dispo_path=dispo_path, trail_path=trail_path)).encode("utf-8")
                self._send(200, payload, "application/json")
            elif path == "/api/sad":
                q = parse_qs(urlparse(self.path).query)
                try:
                    materiality = float(q.get("materiality", ["0"])[0] or 0)
                except ValueError:
                    materiality = 0.0
                current_state = workflow.load(workflow_path)
                current_engagement = workflow.get_engagement(current_state, report)
                from noesis.audit.procedure_execution import merge_run_findings
                effective = merge_run_findings(report, current_engagement)
                payload = _json.dumps(
                    sad(effective, materiality, dispo_path=dispo_path)).encode("utf-8")
                self._send(200, payload, "application/json")
            elif path == "/api/workflow":
                payload = _json.dumps(workflow_snapshot(
                    report, state_path=workflow_path, dispo_path=dispo_path,
                    trail_path=trail_path, evidence_dir=evidence_dir)).encode("utf-8")
                self._send(200, payload, "application/json")
            else:
                self._send(404, b"not found", "text/plain")

        def do_POST(self):
            path = urlparse(self.path).path
            if path not in ("/api/dispose", "/api/workflow", "/api/evidence"):
                self._send(404, b"not found", "text/plain")
                return
            length = int(self.headers.get("Content-Length", 0))
            try:
                body = _json.loads(self.rfile.read(length) or b"{}")
                if path in ("/api/dispose", "/api/evidence"):
                    current_state = workflow.load(workflow_path)
                    current = workflow.get_engagement(current_state, report)
                    if current.get("workpaper_lock", {}).get("status") == "locked":
                        raise ValueError(
                            "workpaper is locked; unlock it before changing evidence")
                if path == "/api/dispose":
                    result = dispose(body["finding_id"], body["status"],
                                     body.get("note", ""), dispo_path=dispo_path,
                                     trail_path=trail_path)
                elif path == "/api/evidence":
                    result = store_evidence_upload(
                        report, body["request_id"], body.get("name", "evidence"),
                        body.get("media_type", ""), body.get("content_base64", ""),
                        evidence_dir=evidence_dir, trail_path=trail_path)
                else:
                    result = update_workflow_decision(
                        report, body["section"], body.get("key", ""),
                        body.get("values", {}), state_path=workflow_path,
                        dispo_path=dispo_path, trail_path=trail_path,
                        evidence_dir=evidence_dir)
                self._send(200, _json.dumps(result).encode("utf-8"),
                           "application/json")
            except (ValueError, KeyError) as exc:
                self._send(400, _json.dumps({"ok": False, "error": str(exc)}).encode(),
                           "application/json")

    return _Handler


def serve_engagement(report: dict, *, port: int = 8790, open_browser: bool = True,
                     dispo_path: str | Path = _DISPO,
                     trail_path: str | Path = _TRAIL,
                     workflow_path: str | Path = _WORKFLOW,
                     evidence_dir: str | Path = _EVIDENCE) -> None:
    """Serve the operable engagement view on 127.0.0.1 (stdlib only, local-first)."""
    import webbrowser
    from http.server import ThreadingHTTPServer

    httpd = ThreadingHTTPServer(
        ("127.0.0.1", port), make_handler(
            report, dispo_path, trail_path, workflow_path, evidence_dir))
    url = f"http://127.0.0.1:{port}/"
    print(f"noesi engagement view -> {url}  (Ctrl-C to stop)")  # noqa: T201
    if open_browser:
        try:
            webbrowser.open(url)
        except Exception:  # noqa: BLE001 — headless is fine
            pass
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nstopped")  # noqa: T201
    finally:
        httpd.server_close()


def main(argv: list[str] | None = None) -> int:
    import argparse
    ap = argparse.ArgumentParser(prog="python -m noesis.audit.engagement_view",
                                 description=__doc__)
    ap.add_argument("--apollo", action="store_true")
    ap.add_argument("--acl")
    ap.add_argument("--company", default="client",
                    help="company name for client role CSV input")
    ap.add_argument("--fye", default="", help="fiscal year end for client input")
    from noesis.audit.engagement_ingest import _CLI_ROLES
    for flag in _CLI_ROLES:
        ap.add_argument(f"--{flag.replace('_', '-')}", metavar="CSV",
                        help=f"client {flag} CSV")
    ap.add_argument("--manifest", metavar="JSON",
                    help="validated field-engagement manifest; serves only the "
                         "hash-verified files it names (see noesis.audit.field_intake)")
    ap.add_argument("--serve", action="store_true",
                    help="serve the operable view (disposition each finding into the trail)")
    ap.add_argument("--port", type=int, default=8790)
    ap.add_argument("--no-open", action="store_true")
    ap.add_argument("--out", default=str(_OUT))
    args = ap.parse_args(argv)

    client_files = {
        role: getattr(args, flag)
        for flag, role in _CLI_ROLES.items() if getattr(args, flag)
    }
    if client_files and (args.apollo or args.acl):
        ap.error("client role CSVs cannot be combined with --apollo or --acl")
    if args.manifest and (args.apollo or args.acl or client_files):
        ap.error("--manifest cannot be combined with --apollo, --acl, or role CSVs")
    report = build_engagement_view(
        acl=args.acl, apollo=args.apollo, client_files=client_files or None,
        company=args.company, fye=args.fye, manifest=args.manifest)
    if args.serve:
        serve_engagement(report, port=args.port, open_browser=not args.no_open)
        return 0
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(render_engagement(report), encoding="utf-8")
    s = report["summary"]
    print(f"engagement view: {report['company']} — {s['verdicts']} verdicts, "  # noqa: T201
          f"{len(report['refusals'])} refusals, phases {list(s['by_phase'])}")
    print(f"written to {out}  (add --serve to disposition findings into the trail)")  # noqa: T201
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
