# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""Bank/GL closure: deterministic payment -> bank -> GL reconciliation."""

from datetime import date
from types import SimpleNamespace as NS

from noesis.audit.closure import bank_gl_closure
from noesis.audit.unified import classify_verdict


def table(records):
    return NS(records=records)


def _payments():
    return table([
        {"payment_number": "P1", "voucher_number": "V1", "payment_amount": 100.0,
         "payment_date": date(2023, 1, 15)},   # clean end-to-end
        {"payment_number": "P2", "voucher_number": "V2", "payment_amount": 50.0,
         "payment_date": date(2023, 1, 20)},   # never clears the bank
        {"payment_number": "P3", "voucher_number": "V3", "payment_amount": 75.0,
         "payment_date": date(2023, 1, 25)},   # GL posts in the wrong period
    ])


def _full_engagement():
    return {
        "Payments": _payments(),
        "Bank": table([
            {"bank_txn_id": "B1", "payment_number": "P1", "amount": 100.0,
             "bank_date": date(2023, 1, 16)},
            {"bank_txn_id": "B3", "payment_number": "P3", "amount": 75.0,
             "bank_date": date(2023, 1, 26)},
            {"bank_txn_id": "B9", "payment_number": "GHOST", "amount": 999.0,
             "bank_date": date(2023, 1, 28)},   # unrecorded outflow
        ]),
        "GL": table([
            {"gl_entry_id": "G1", "account": "2000", "reference": "P1",
             "amount": 100.0, "gl_date": date(2023, 1, 15)},
            {"gl_entry_id": "G2", "account": "2000", "reference": "P2",
             "amount": 50.0, "gl_date": date(2023, 1, 20)},
            {"gl_entry_id": "G3", "account": "2000", "reference": "P3",
             "amount": 75.0, "gl_date": date(2023, 2, 3)},   # Feb, paid in Jan
        ]),
    }


def test_absent_bank_and_gl_are_refused_not_faked():
    result = bank_gl_closure({"Payments": _payments()})
    assert result["findings"] == []
    procedures = {r["procedure"] for r in result["refusals"]}
    assert procedures == {"bank_clearing", "gl_posting", "subledger_gl_balance_tie"}


def test_full_closure_catches_the_planted_exceptions():
    result = bank_gl_closure(_full_engagement())
    by_policy = {}
    for f in result["findings"]:
        by_policy.setdefault(f.policy, []).append(f)

    # P2 never clears the bank -> expected-but-missing.
    clearing = by_policy["closure.bank_clearing_v1"]
    assert len(clearing) == 1 and clearing[0].verdict == "ORPHAN"
    assert "P2" in clearing[0].reason
    # P3 posts to GL in the wrong period -> proved cutoff exception.
    period = by_policy["closure.gl_period_v1"]
    assert len(period) == 1 and period[0].verdict == "CLASH"
    assert period[0].evidence["finding_class"] == "PROVED_EXCEPTION"
    # A bank outflow with no recorded payment -> unrecorded disbursement.
    assert len(by_policy["closure.bank_unrecorded_v1"]) == 1

    s = result["stats"]
    assert s["bank_matched"] == 2 and s["gl_matched"] == 2
    assert s["clearing_exceptions"] == 1 and s["posting_exceptions"] == 1
    assert s["unrecorded_bank_outflows"] == 1
    # With bank+GL present, only the balance tie is refused (needs control balances).
    assert {r["procedure"] for r in result["refusals"]} == {"subledger_gl_balance_tie"}


def test_bank_amount_mismatch_is_a_clash():
    tables = {
        "Payments": table([{"payment_number": "P1", "voucher_number": "V1",
                            "payment_amount": 100.0, "payment_date": date(2023, 1, 1)}]),
        "Bank": table([{"bank_txn_id": "B1", "payment_number": "P1",
                        "amount": 140.0, "bank_date": date(2023, 1, 2)}]),
    }
    findings = bank_gl_closure(tables)["findings"]
    clash = [f for f in findings if f.policy == "closure.bank_clearing_v1"]
    assert len(clash) == 1 and clash[0].verdict == "CLASH"
    assert clash[0].evidence["bank_amount"] == 140.0


def test_closure_findings_tag_into_cash_and_fs_cycles():
    result = bank_gl_closure(_full_engagement())
    tags = {f.policy: classify_verdict(f)["cycle"] for f in result["findings"]}
    assert tags["closure.bank_clearing_v1"] == "cash"
    assert tags["closure.gl_period_v1"] == "financial_statements"
