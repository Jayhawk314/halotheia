# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""run — audit a whole engagement and grade every cycle against the answer key.

Single entry point:

    python -m noesis.audit

Programmatic:

    from noesis.audit import build_apollo, run_audit
    report = run_audit(build_apollo())

Two kinds of output, kept honestly separate:
  * **recompute exceptions** — precise findings, graded vs the seeded answer key
    (a false one counts against precision);
  * **risk indicators** — journal-entry red flags, analytical-review ratio swings,
    confirmation non-replies, and Benford conformity: screening that *directs
    attention*, surfaced for review, never counted as a false positive.
"""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

from noesis.audit.ap_bridge import ap_findings
from noesis.audit.engagement import CYCLES, Engagement, grade
from noesis.audit.modules import (
    DETECTORS, FYE_DETECTORS, analytical_review, benford_first_digit, journal_entry_tests,
    tb_subledger_ties, trial_balance_integrity,
)
from noesis.audit.reconstruct import build_apollo
from noesis.seam.verdict import SeamVerdict

_STATE = Path(__file__).resolve().parent.parent.parent / "state"
_RECEIPTS = _STATE / "audit_receipts.jsonl"


def audit(e: Engagement) -> list[dict]:
    """Run every module; return all findings (exceptions and risk indicators)."""
    findings: list[dict] = []
    fye = date.fromisoformat(e.fye)
    for detector in DETECTORS:
        kwargs = {"fye": fye} if detector in FYE_DETECTORS else {}
        findings += detector(e.subledgers, **kwargs)
    findings += ap_findings(e.subledgers)          # the standalone AP-recovery module, wired in
    findings += tb_subledger_ties(e.trial_balance, e.subledgers)
    findings += trial_balance_integrity(e.trial_balance)
    findings += journal_entry_tests(e.subledgers, fye=fye)
    if e.prior_trial_balance:
        findings += analytical_review(e.trial_balance, e.prior_trial_balance)
    return findings


def to_verdict(f: dict) -> SeamVerdict:
    """Map a finding to a canonical, content-addressed receipt."""
    return SeamVerdict(
        domain="apollo_audit", key=(f["cycle"], f["misstatement_id"] or f["account"]),
        verdict=("CLASH" if f["kind"] == "exception" else "TENSION"),
        policy=f"audit.{f['cycle']}", sources=("recorded", "audit_evidence"),
        score=abs(f["amount"]), reason=f["description"],
        evidence={"account": f["account"], "misstatement_id": f["misstatement_id"], "kind": f["kind"]},
    )


def run_audit(e: Engagement) -> dict:
    """Run the full audit and return a structured report (no printing, no I/O)."""
    findings = audit(e)
    exceptions = [f for f in findings if f["kind"] == "exception"]
    risks = [f for f in findings if f["kind"] == "risk"]

    by_cycle, tc, ts, tfp, tpf = {}, 0, 0, 0, 0
    for cycle in CYCLES:
        cycle_findings = [f for f in exceptions if f["cycle"] == cycle]
        caught = {f["misstatement_id"] for f in cycle_findings if f["misstatement_id"]}
        g = grade(caught, e.answer_key, cycle=cycle, finding_kind="exception")
        valid_ids = {
            m.id for m in e.answer_key
            if m.cycle == cycle and m.finding_kind == "exception"
        }
        fp = sum(1 for f in cycle_findings if f["misstatement_id"] not in valid_ids)
        tp = len(cycle_findings) - fp
        if g["seeded"] == 0 and fp == 0:
            continue
        by_cycle[cycle] = {
            **g,
            "false_positive_ids": g["false_positives"],
            "false_positives": fp,
            "finding_count": len(cycle_findings),
            "precision": tp / len(cycle_findings) if cycle_findings else None,
        }
        tc += g["caught"]; ts += g["seeded"]; tfp += fp; tpf += tp

    exception_totals = {
        "seeded": ts,
        "caught": tc,
        "finding_count": len(exceptions),
        "false_positives": tfp,
        "recall": tc / ts if ts else None,
        "precision": tpf / (tpf + tfp) if tpf + tfp else None,
    }
    risk_ids = {f["misstatement_id"] for f in risks if f["misstatement_id"]}
    advisory = grade(risk_ids, e.answer_key, finding_kind="risk")
    advisory["review_flags"] = len(risks)
    advisory["coverage"] = advisory.pop("recall")

    all_key_ids = {m.id for m in e.answer_key}
    covered_ids = {
        f["misstatement_id"] for f in findings
        if f["misstatement_id"] in all_key_ids
    }
    coverage = {
        "seeded": len(all_key_ids),
        "caught": len(covered_ids),
        "false_positives": tfp,
        "recall": len(covered_ids) / len(all_key_ids) if all_key_ids else None,
    }
    verdicts = [to_verdict(f).to_dict() for f in findings]

    return {
        "company": e.company, "fye": e.fye, "reconstructed": e.reconstructed,
        "findings": findings, "exceptions": exceptions, "risks": risks,
        "by_cycle": by_cycle, "benford": benford_first_digit(e.subledgers),
        "verdicts": verdicts,
        "exception_totals": exception_totals,
        "advisory_coverage": advisory,
        "answer_key_coverage": coverage,
        "totals": coverage,  # compatibility alias; this is coverage, not exception recall
    }


def write_receipts(findings: list[dict], path: Path = _RECEIPTS) -> int:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as fh:
        for f in findings:
            fh.write(json.dumps(to_verdict(f).to_dict(), ensure_ascii=False) + "\n")
    return len(findings)


def print_report(r: dict) -> None:
    coverage = r["answer_key_coverage"]
    t = r["exception_totals"]
    print(f"engagement: {r['company']} — FYE {r['fye']}"  # noqa: T201
          f"{'  (reconstructed balances)' if r['reconstructed'] else ''}")
    print(f"answer-key coverage: {coverage['caught']}/{coverage['seeded']}   "  # noqa: T201
          f"exception findings: {len(r['exceptions'])}   "
          f"risk indicators: {len(r['risks'])}\n")

    print("RECOMPUTE EXCEPTIONS  (graded vs answer key)")  # noqa: T201
    print(f"{'cycle':<20} {'seeded':>6} {'caught':>6} {'FP':>3}  recall")  # noqa: T201
    print("-" * 46)  # noqa: T201
    for cycle, g in r["by_cycle"].items():
        rec = "-" if g["recall"] is None else f"{g['recall']:.2f}"
        print(f"{cycle:<20} {g['seeded']:>6} {g['caught']:>6} {g['false_positives']:>3}  {rec}"  # noqa: T201
              + (f"   missed {g['missed']}" if g["missed"] else ""))
    print("-" * 46)  # noqa: T201
    print(f"{'TOTAL':<20} {t['seeded']:>6} {t['caught']:>6} {t['false_positives']:>3}  {t['recall']:.2f}"  # noqa: T201
          f"   precision {t['precision']:.2f}\n")

    print("RISK INDICATORS  (advisory — surfaced for review, not graded)")  # noqa: T201
    je = [f for f in r["risks"] if f["cycle"] == "journal_entries"]
    print(f"journal-entry testing: {len(je)} entries flagged for review")  # noqa: T201
    for f in sorted(je, key=lambda x: len(x["description"]), reverse=True):
        seed = " <== seeded fraud" if f["misstatement_id"] else ""
        print(f"  ${f['amount']:>12,.0f}  {f['description']}{seed}")  # noqa: T201
    other = [f for f in r["risks"] if f["cycle"] != "journal_entries"]
    print(f"analytical review & other advisory: {len(other)} flags")  # noqa: T201
    for f in other:
        print(f"  [{f['cycle']}] {f['description']}")  # noqa: T201
    b = r["benford"]
    print(f"Benford (JE amounts): n={b['n']}, MAD={b['mad']:.4f} -> {b['verdict']}"  # noqa: T201
          "  (screens for pervasive manipulation; one fraudulent entry won't move it)")
    a = r["advisory_coverage"]
    print(f"Seeded advisory signals surfaced: {a['caught']}/{a['seeded']} "  # noqa: T201
          f"(among {a['review_flags']} review flags)")


def main() -> int:
    r = run_audit(build_apollo())
    print_report(r)
    n = write_receipts(r["findings"])
    print(f"\nreceipts: {n} written to state/audit_receipts.jsonl")  # noqa: T201
    if r["reconstructed"]:
        print("(reconstructed engagement — high recall is by construction; "  # noqa: T201
              "load the real casebook balances for a true accuracy test)")
    return 0 if r["exception_totals"]["false_positives"] == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
