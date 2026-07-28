# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""Tests for real GL/CSV ingestion: column detection, coverage/refusal, procedures."""

from __future__ import annotations

import csv
from datetime import date
from pathlib import Path

from noesis.audit.gl import GLMap, analyze, detect_columns, ingest_file, load_gl

_FIX = Path(__file__).parent / "fixtures"


def _write(path: Path, headers: list[str], rows: list[tuple]) -> None:
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(headers)
        w.writerows(rows)


def test_detect_columns_maps_messy_headers() -> None:
    g = detect_columns(["Journal No", "Posting Date", "GL Account No.", "Acct Name",
                        "DR Amount", "CR Amount", "Line Description", "Entered By", "Source Code"])
    assert g.je_no == "Journal No" and g.account == "GL Account No." and g.date == "Posting Date"
    assert g.debit == "DR Amount" and g.credit == "CR Amount"
    assert g.user == "Entered By" and g.source == "Source Code"


def test_ingest_messy_je_file() -> None:
    r = ingest_file(str(_FIX / "gl_messy.csv"), fye=date(2023, 12, 31))
    assert r["meta"]["kind"] == "journal_entries" and r["meta"]["has_je_no"]
    assert r["foots"] is False and r["residual"] == 100.0
    kinds = [(v.verdict, v.policy) for v in r["verdicts"]]
    assert ("CLASH", "gl.foots_v1") in kinds
    assert ("CLASH", "gl.je_balance_v1") in kinds                 # JE-1003 out of balance
    assert any(p == "gl.je_risk_v1" and vd == "TENSION" for vd, p in kinds)   # JE-9001 flagged
    # a routine AR batch is NOT flagged manual (precision), and Benford is refused on 8 lines
    assert any(c["check"] == "Benford" for c in r["checks_refused"])
    assert all(len(v.receipt_id) == 64 for v in r["verdicts"])


def test_trial_balance_path_refuses_je_checks(tmp_path) -> None:
    tb = tmp_path / "tb.csv"
    _write(tb, ["Account", "Account Name", "Ending Balance"],
           [("1000", "Cash", "50000"), ("1200", "Accounts Receivable", "30000"),
            ("2000", "Accounts Payable", "-40000"), ("3000", "Equity", "-39500")])  # sums to +500
    r = ingest_file(str(tb))
    assert r["meta"]["kind"] == "trial_balance"
    assert r["foots"] is False and r["residual"] == 500.0
    refused = {c["check"] for c in r["checks_refused"]}
    assert "journal-entry risk" in refused and "journal entries balance" in refused


def test_override_forces_column_mapping(tmp_path) -> None:
    f = tmp_path / "odd.csv"
    _write(f, ["Ledger Code", "Val"], [("4000", "100.00"), ("1000", "-100.00")])
    # "Val" isn't auto-detected as amount; the override names it explicitly.
    r = ingest_file(str(f), GLMap(account="Ledger Code", amount="Val"))
    assert "error" not in r and r["foots"] is True and r["meta"]["loaded"] == 2


def test_missing_amount_columns_is_refused_not_crashed(tmp_path) -> None:
    f = tmp_path / "noamt.csv"
    _write(f, ["Account", "Notes"], [("1000", "hello")])
    r = ingest_file(str(f))
    assert "error" in r and "amount" in r["error"]


def test_benford_runs_on_a_real_sized_sample(tmp_path) -> None:
    f = tmp_path / "big.csv"
    rows = [("A", f"{(i * 37) % 900 + 100}.00") for i in range(200)]  # 200 varied amounts
    _write(f, ["Account", "Amount"], rows)
    r = ingest_file(str(f))
    assert "Benford" in r["checks_ran"]
    assert any(v.policy == "gl.benford_first_digit_v1" for v in r["verdicts"])


if __name__ == "__main__":
    import pytest
    raise SystemExit(pytest.main([__file__, "-q"]))


def test_uploaded_gl_routes_account_twins_through_local_komposos(tmp_path) -> None:
    ledger = tmp_path / "account_twins.csv"
    _write(
        ledger,
        ["Journal No", "Posting Date", "Account", "Account Name", "Debit", "Credit", "Entered By", "Source"],
        [
            ("JE-A1", "01/02/2024", "A100", "Expense Alpha", "100", "", "user1", "AP"),
            ("JE-A1", "01/02/2024", "CASH", "Cash", "", "100", "user1", "AP"),
            ("JE-A2", "01/03/2024", "A100", "Expense Alpha", "200", "", "user1", "AP"),
            ("JE-A2", "01/03/2024", "CASH", "Cash", "", "200", "user1", "AP"),
            ("JE-B1", "01/02/2024", "B200", "Expense Beta", "100", "", "user1", "AP"),
            ("JE-B1", "01/02/2024", "CASH", "Cash", "", "100", "user1", "AP"),
            ("JE-B2", "01/03/2024", "B200", "Expense Beta", "200", "", "user1", "AP"),
            ("JE-B2", "01/03/2024", "CASH", "Cash", "", "200", "user1", "AP"),
        ],
    )
    result = ingest_file(str(ledger))
    structural = result["structural_coherence"]
    route = structural["routing"]["account_relational_twins"]
    assert route["komposos_invoked"] is True
    assert route["candidates"] == route["escalated"] == 1
    finding = next(v for v in result["verdicts"] if v.policy == "gl.structural_coherence_v1")
    assert finding.evidence["finding_class"] == "STRUCTURAL_ANOMALY"
    assert finding.evidence["mechanism"] == "audit_yoneda_fingerprint_on_komposos_category"
    assert finding.evidence["accounts"] == ["A100", "B200"]
    assert all(len(row["content_hash"]) == 64 for row in finding.evidence["source_rows"])
    assert len(finding.receipt_id) == 64
