# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""Tests for the AP-recovery CLASH monitor: falsifiable result and honest checks."""

from __future__ import annotations

import pytest

from noesis.ap import canonical_invoice, generate_case, naive_controls, recover, score
from noesis.ap.checks import duplicates, splits
from noesis.ap.first_result import run
from noesis.ap.model import Record
from noesis.ap.verdicts import to_verdict


def test_first_result_recovers_and_beats_erp_control() -> None:
    r = run()
    p, n = r["proper"], r["naive"]
    assert p["recall"] >= 0.95 and p["precision"] >= 0.95
    # The seam-aware pass recovers far more dollars than the ERP's exact controls.
    assert p["dollars_found"] > 5 * n["dollars_found"]
    assert n["recall"] <= 0.35  # the control only catches exact re-keys


def test_canonical_invoice_collapses_reformatting_only() -> None:
    assert canonical_invoice("INV-0045") == canonical_invoice("inv 45") == "INV45"
    assert canonical_invoice("INV000045") == "INV45"
    assert canonical_invoice("INV46") != canonical_invoice("INV45")  # a coincidence stays distinct


def test_canonical_dedup_finds_what_exact_misses() -> None:
    recs = [
        Record(0, "V1", "INV-0007", 100.0, 1),
        Record(1, "V1", "inv 7", 100.0, 3),        # same invoice, reformatted
        Record(2, "V1", "INV0008", 100.0, 1),      # a different invoice, same amount
    ]
    proper = duplicates(recs, canonical=True)
    naive = duplicates(recs, canonical=False)
    assert len(proper) == 1 and set(proper[0].record_ids) == {0, 1}
    assert naive == []  # exact-string matching sees three distinct invoice numbers


def test_split_detects_structuring_not_normal_spend() -> None:
    thr = 5000.0
    structured = [
        Record(0, "V9", "A1", 3000.0, 10),
        Record(1, "V9", "A2", 3200.0, 10),         # same day, both under, sum over
    ]
    normal = [
        Record(2, "V9", "B1", 400.0, 20),
        Record(3, "V9", "B2", 500.0, 20),          # same day but nowhere near the limit
    ]
    assert len(splits(structured, thr)) == 1
    assert splits(normal, thr) == []


def test_findings_map_to_valid_canonical_verdicts() -> None:
    case = generate_case(seed=1)
    found = recover(case.records, threshold=case.threshold, po_required=case.po_required)
    verdicts = [to_verdict(f) for f in found]
    kinds = {v.verdict for v in verdicts}
    assert kinds <= {"CLASH", "ORPHAN"}
    # Every verdict is a valid, content-addressed canonical receipt.
    assert all(len(v.receipt_id) == 64 for v in verdicts)


def test_reader_aggregates_line_items_and_gates_checks() -> None:
    from noesis.ap.reader import ColumnMap, load_records, run_audit

    # A two-line invoice (should be one payment), plus the same invoice re-paid on
    # a different check (a genuine duplicate that must survive aggregation).
    rows = [
        {"v": "ACME", "inv": "INV-100", "chk": "500", "amt": "$1,000.00", "d": "01/05/2024"},
        {"v": "ACME", "inv": "INV-100", "chk": "500", "amt": "$250.00", "d": "01/05/2024"},
        {"v": "ACME", "inv": "inv 100", "chk": "731", "amt": "$1,250.00", "d": "02/09/2024"},
    ]
    cmap = ColumnMap(vendor="v", amount="amt", date="d", invoice_no="inv")
    records, meta = load_records(rows, cmap, aggregate_keys=("v", "inv", "chk"))
    assert meta["line_items_in"] == 3 and meta["payments"] == 2  # two lines collapsed to one payment

    result = run_audit(records, cmap, threshold=5000.0)
    dup = [f for f in result["findings"] if f.kind == "DUPLICATE"]
    assert len(dup) == 1  # the same invoice paid on two checks, caught across reformatting
    # No PO/receipt columns -> those checks are honestly skipped, not faked.
    assert any("OVERBILL" in s for s in result["checks_skipped"])


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-q"]))
