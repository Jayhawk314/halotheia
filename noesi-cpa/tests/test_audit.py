# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""Tests for the whole-company audit engine on the Apollo Shoes engagement."""

from __future__ import annotations

from copy import deepcopy
from datetime import date

import pytest

from noesis.audit.engagement import grade
from noesis.audit.modules import bank_reconciliation, fixed_assets, revenue_cutoff
from noesis.audit.reconstruct import build_apollo
from noesis.audit.run import audit, run_audit, to_verdict


def test_all_seeded_misstatements_caught_no_false_positives() -> None:
    e = build_apollo()
    findings = audit(e)
    caught = {f["misstatement_id"] for f in findings if f["misstatement_id"]}
    seeded = {m.id for m in e.answer_key}
    assert caught == seeded                       # every cycle's error surfaced (incl. JE-1)
    # No recompute EXCEPTION is raised without matching a real seeded error (precision).
    exceptions = [f for f in findings if f["kind"] == "exception"]
    assert all(f["misstatement_id"] for f in exceptions)


def test_report_separates_exceptions_from_advisory_coverage() -> None:
    r = run_audit(build_apollo())
    assert r["answer_key_coverage"]["caught"] == 18
    assert r["exception_totals"] == {
        "seeded": 17, "caught": 17, "finding_count": 18,
        "false_positives": 0, "recall": 1.0, "precision": 1.0,
    }
    assert r["advisory_coverage"]["seeded"] == 1
    assert r["advisory_coverage"]["caught"] == 1
    assert "journal_entries" not in r["by_cycle"]
    assert all(len(v["receipt_id"]) == 64 for v in r["verdicts"])


def test_grade_reports_recall_and_misses() -> None:
    e = build_apollo()
    g = grade({"AR-1"}, e.answer_key, cycle="revenue_ar")
    assert g["seeded"] == 5 and g["caught"] == 1
    assert set(g["missed"]) == {"AR-2", "AR-3", "PPD-1", "CONF-1"}


def test_detectors_use_real_logic_not_the_tag() -> None:
    e = build_apollo()
    # Cutoff flags the after-year-end shipments and leaves clean in-period sales alone.
    cut = revenue_cutoff(e.subledgers)
    assert {f["misstatement_id"] for f in cut} == {"AR-1"}
    # Fixed assets: recompute catches under-depreciation AND the disposed-but-present asset.
    fa = fixed_assets(e.subledgers)
    assert {f["misstatement_id"] for f in fa} == {"FA-1", "FA-2"}
    # Bank rec residual is the real $7,000 overstatement.
    br = bank_reconciliation(e.subledgers)
    assert len(br) == 1 and abs(br[0]["amount"]) == 7000


def test_truth_tags_do_not_drive_detection() -> None:
    e = build_apollo()
    tagged = audit(e)
    clean = deepcopy(e)

    def strip(value):
        if isinstance(value, dict):
            value.pop("_ms", None)
            for child in value.values():
                strip(child)
        elif isinstance(value, list):
            for child in value:
                strip(child)

    strip(clean.subledgers)
    untagged = audit(clean)
    project = lambda rows: sorted(  # noqa: E731
        (r["cycle"], r["account"], r["amount"], r["description"], r["kind"])
        for r in rows
    )
    assert project(untagged) == project(tagged)
    assert not any(r["misstatement_id"] for r in untagged)


def test_fiscal_year_is_not_hard_coded() -> None:
    e = build_apollo()
    assert revenue_cutoff(e.subledgers)
    assert revenue_cutoff(e.subledgers, fye=date(2015, 12, 31)) == []


def test_findings_map_to_valid_receipts() -> None:
    e = build_apollo()
    for f in audit(e):
        v = to_verdict(f)
        assert v.verdict in {"CLASH", "TENSION"} and len(v.receipt_id) == 64


def test_journal_entry_testing_and_analytics() -> None:
    from noesis.audit.modules import analytical_review, benford_first_digit, journal_entry_tests

    e = build_apollo()
    je = journal_entry_tests(e.subledgers)
    assert any(f["misstatement_id"] == "JE-1" for f in je)          # the seeded fraud is surfaced
    assert all(f["kind"] == "risk" for f in je)                     # JE flags are advisory, not exceptions
    ratios = analytical_review(e.trial_balance, e.prior_trial_balance)
    assert len(ratios) >= 4 and all(f["kind"] == "risk" for f in ratios)
    b = benford_first_digit(e.subledgers)
    assert b["n"] > 1000 and b["mad"] < 0.012                       # conforms: no pervasive manipulation


def test_ap_module_wired_into_engagement() -> None:
    from noesis.audit.ap_bridge import ap_findings

    e = build_apollo()
    found = ap_findings(e.subledgers)
    caught = {f["misstatement_id"] for f in found}
    assert {"AP-2", "AP-3"} <= caught                       # duplicate + split found via the AP module
    assert all(f["misstatement_id"] for f in found)         # no clean payment flagged (precision)
    assert all(f["cycle"] == "payables" for f in found)


def test_tb_subledger_ties() -> None:
    from noesis.audit.modules import tb_subledger_ties

    e = build_apollo()
    ties = tb_subledger_ties(e.trial_balance, e.subledgers)
    # AR agrees to its control (clean) — only the seeded AP break is flagged.
    assert {f["misstatement_id"] for f in ties} == {"TIE-1"}
    ap_tie = next(f for f in ties if f["misstatement_id"] == "TIE-1")
    assert abs(ap_tie["amount"]) == 40000 and ap_tie["cycle"] == "payables"


def test_confirmations_and_inventory_count_clashes() -> None:
    from noesis.audit.modules import ar_confirmations, inventory_count

    e = build_apollo()
    conf = ar_confirmations(e.subledgers)
    exc = [f for f in conf if f["kind"] == "exception"]
    assert {f["misstatement_id"] for f in exc} == {"CONF-1"}       # the disputed balance
    assert any(f["kind"] == "risk" for f in conf)                  # the no-reply is advisory
    counts = inventory_count(e.subledgers)
    assert {f["misstatement_id"] for f in counts} == {"COUNT-1"}   # the count shortage
    assert abs(counts[0]["amount"]) == 80 * 48                     # 80 units short at $48


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-q"]))
