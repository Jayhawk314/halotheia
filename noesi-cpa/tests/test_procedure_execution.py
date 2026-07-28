# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""Deterministic executors for evidence-unlocked audit procedures."""

from noesis.audit.procedure_execution import execute_procedure


def test_goods_receipt_match_emits_missing_and_amount_exceptions():
    tables = {
        "Vouchers": [
            {"voucher_number": "I1", "po_number": "PO1", "voucher_amount": 100.0},
            {"voucher_number": "I2", "po_number": "PO2", "voucher_amount": 80.0},
        ],
        "Goods_receipts": [
            {"receipt_number": "R1", "po_number": "PO1", "received_amount": 60.0},
        ],
    }
    findings, summary = execute_procedure("ap.three_way_receipt_match", tables)
    assert summary == {"population": 2, "exceptions": 2}
    assert {item.verdict for item in findings} == {"CLASH", "ORPHAN"}
    assert all(len(item.receipt_id) == 64 for item in findings)


def test_ap_control_balance_tie_is_a_sealed_reconciliation_exception():
    findings, summary = execute_procedure("ap.subledger_gl_balance_tie", {
        "AP_control_balance": [{
            "period_end": "2025-12-31", "subledger_balance": 125000.0,
            "gl_balance": 120000.0,
        }],
    })
    assert summary == {"population": 1, "exceptions": 1}
    assert findings[0].verdict == "CLASH"
    assert findings[0].score == 5000.0
    assert findings[0].evidence["difference"] == 5000.0


def test_split_payment_executor_uses_approved_threshold_value():
    findings, summary = execute_procedure("ap.split_payment_review", {
        "Payments": [
            {"payment_number": "P1", "vendor_number": "V1",
             "payment_amount": 6000.0, "payment_date": "2025-03-01"},
            {"payment_number": "P2", "vendor_number": "V1",
             "payment_amount": 5000.0, "payment_date": "2025-03-01"},
            {"payment_number": "P3", "vendor_number": "V2",
             "payment_amount": 2000.0, "payment_date": "2025-03-01"},
        ],
    }, {"split_threshold": "10000"})
    assert summary["population"] == 3 and summary["exceptions"] == 1
    assert findings[0].verdict == "TENSION"
    assert findings[0].evidence["payment_numbers"] == ["P1", "P2"]
