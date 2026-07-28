# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""ACL-equivalent baseline and the honest ACL-vs-noesi head-to-head."""

from datetime import date
from pathlib import Path
from types import SimpleNamespace as NS

import pytest

from noesis.audit.acl_baseline import (
    duplicate_payments,
    payment_voucher_mismatch,
    run_acl_baseline,
    segregation_of_duties,
    three_way_match,
    voucher_overbill,
)
from noesis.audit.head_to_head import head_to_head
from noesis.audit.rockwood import read_tables


def table(records):
    return NS(records=records)


def _tables():
    return {
        "Purchase_orders": table([
            {"po_number": "PO1", "vendor_number": "V1", "po_amount": 100.0},
        ]),
        "Vouchers": table([
            {"voucher_number": "VO1", "po_number": "PO1", "vendor_number": "V1",
             "voucher_amount": 100.0},
            {"voucher_number": "VO2", "po_number": "PO1", "vendor_number": "V1",
             "voucher_amount": 200.0},  # overbill vs PO
            {"voucher_number": "VOD", "po_number": "PO1", "vendor_number": "V9",
             "voucher_amount": 75.0},   # valid, coherent voucher for the duplicate pair
        ]),
        "Payments": table([
            {"payment_number": "PAY1", "voucher_number": "VO1", "vendor_number": "V1",
             "payment_amount": 100.0},                                   # clean
            {"payment_number": "PAY2", "voucher_number": "VO-GONE",       # broken chain
             "vendor_number": "V1", "payment_amount": 50.0},
            {"payment_number": "PAY3", "voucher_number": "VO1", "vendor_number": "V1",
             "payment_amount": 150.0},                                    # mismatch vs VO1
            {"payment_number": "DUP1", "voucher_number": "VOD", "vendor_number": "V9",
             "payment_amount": 75.0},
            {"payment_number": "DUP2", "voucher_number": "VOD", "vendor_number": "V9",
             "payment_amount": 75.0},                                     # duplicate of DUP1
        ]),
    }


def test_acl_baseline_checks_fire_as_expected():
    t = _tables()
    assert {v.key[1] for v in three_way_match(t)} == {"PAY2"}
    assert {v.key[1] for v in payment_voucher_mismatch(t)} == {"PAY3"}
    assert {v.key[1] for v in voucher_overbill(t)} == {"VO2"}
    assert len(duplicate_payments(t)) == 1
    # No self-approval columns -> SoD stays silent (not a per-row exception here).
    assert segregation_of_duties(t) == []
    assert len(run_acl_baseline(t)) == 4


_ACL = Path("data/external/audit/acl_sample/extracted/ACL_Rockwood/ACL_Rockwood.ACL")


@pytest.mark.skipif(not _ACL.exists(), reason="Rockwood corpus not present")
def test_head_to_head_shows_structural_only_wins_honestly():
    report = head_to_head(read_tables(str(_ACL)))
    assert report["accuracy_claim_allowed"] is False
    acl = report["injected_scores"]["acl_script"]
    noesi = report["injected_scores"]["noesi_structural"]
    # A fair ACL script catches the per-record/per-join conditions and no controls.
    assert acl["recall"] == 0.5
    assert acl["specificity"] == 1.0
    # noesi catches those plus the two genuinely structural conditions.
    assert noesi["recall"] == 1.0
    assert noesi["specificity"] == 1.0
    assert set(report["caught_only_by_noesi"]) == {"I-ALIAS", "I-CYCLE"}
    assert report["caught_only_by_acl"] == []
