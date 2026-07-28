# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""Tests for the Rockwood whole-company Engagement mapping and seam check.

The referential-integrity core is tested deterministically on synthetic tables.
Corpus integration tests reproduce the real mapping and orphan counts and are
skipped when the gitignored publisher archive is absent.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from noesis.audit.rockwood import (
    JOINS,
    Join,
    ap_recovery,
    build_engagement,
    coverage_report,
    orphan_verdicts,
    referential_integrity,
)

_ACL = Path("data/external/audit/acl_sample/extracted/ACL_Rockwood/ACL_Rockwood.ACL")


def test_orphan_verdicts_flag_only_unmatched_children() -> None:
    join = Join("Shipments", "customer_number", "Customers", "customer_number",
                "shipping_number", "items_shipped")
    children = [
        {"shipping_number": "S1", "customer_number": "C1", "items_shipped": 3},
        {"shipping_number": "S2", "customer_number": "C9", "items_shipped": 5},  # orphan
    ]
    v = orphan_verdicts(children, {"C1", "C2"}, join)
    assert len(v) == 1
    assert v[0].verdict == "ORPHAN" and v[0].sources == ("Shipments",)
    assert v[0].evidence["missing_value"] == "C9"
    assert v[0].score == 5.0
    assert len(v[0].receipt_id) == 64   # content-addressed receipt


def test_missing_foreign_key_is_not_an_orphan() -> None:
    join = JOINS[0]
    v = orphan_verdicts([{join.child_pk: "X", join.child_key: None}], set(), join)
    assert v == []   # a blank FK is not a dangling reference


def test_ap_recovery_finds_dup_and_overbill_and_refuses_unsupported() -> None:
    from datetime import date
    from types import SimpleNamespace as NS

    payments = NS(records=[
        {"payment_number": "P1", "vendor_number": "V1", "voucher_number": "VO1",
         "payment_amount": 100.0, "payment_date": date(2014, 1, 1)},
        {"payment_number": "P2", "vendor_number": "V1", "voucher_number": "VO1",
         "payment_amount": 100.0, "payment_date": date(2014, 1, 5)},   # duplicate payment
    ])
    vouchers = NS(records=[
        {"voucher_number": "VO9", "vendor_number": "V1", "po_number": "PO1",
         "voucher_amount": 150.0},                                     # over its PO
    ])
    pos = NS(records=[{"po_number": "PO1", "po_amount": 100.0}])

    r = ap_recovery({"Payments": payments, "Vouchers": vouchers, "Purchase_orders": pos})
    assert len(r["findings"]) == 2                        # one duplicate + one overbill
    assert r["recovered"] == 150.0                        # $100 duplicate + $50 overbill
    assert all(len(v.receipt_id) == 64 for v in r["findings"])
    assert all("parameters" in v.evidence for v in r["findings"])   # step 5
    refused = {c["check"] for c in r["checks_refused"]}
    assert "SPLIT" in refused and "NO_PO / NO_RECEIPT" in refused


@pytest.mark.skipif(not _ACL.exists(), reason="ACL sample corpus not present")
def test_ap_recovery_real_rockwood_is_clean() -> None:
    from noesis.audit.rockwood import read_tables
    r = ap_recovery(read_tables(str(_ACL)))
    assert r["recovered"] == 0.0 and r["findings"] == []   # no duplicates, no overbills
    checks = {c["check"] for c in r["checks_ran"]}
    assert checks == {"DUPLICATE (voucher-keyed)", "OVERBILL (voucher vs PO)"}


@pytest.mark.skipif(not _ACL.exists(), reason="ACL sample corpus not present")
def test_engagement_maps_all_tables_without_answer_key() -> None:
    e = build_engagement(str(_ACL))
    assert e.company == "Rockwood" and e.answer_key == [] and e.reconstructed is False
    assert e.fye == "2014-12-31"
    for key in ("customers", "vendors", "inventory", "invoices", "payments", "employees"):
        assert e.subledgers[key], f"{key} subledger should be populated"
    assert len(e.subledgers["customers"]) == 29909


@pytest.mark.skipif(not _ACL.exists(), reason="ACL sample corpus not present")
def test_referential_integrity_real_counts_and_coverage() -> None:
    r = coverage_report(str(_ACL))
    assert r["tables_mapped"] == 17
    # Native columns are refused, not decoded.
    assert r["tables"]["Vouchers_items"]["refused_fields"] == ["item_number"]
    assert r["tables"]["Purchase_orders_items"]["refused_fields"] == ["line_number"]

    ri = r["referential_integrity"]
    assert ri["orphan_total"] == 15
    orphans = {j["join"]: j["orphans"] for j in ri["joins_run"]}
    assert orphans["Payments.voucher_number->Vouchers"] == 8
    assert orphans["Shipments.customer_number->Customers"] == 4
    assert orphans["Vouchers.po_number->Purchase_orders"] == 1
    # No precision/recall is claimed; the honest refusals are stated.
    assert "precision_recall" in r["refused_procedures"]
    assert all(len(v.receipt_id) == 64 for v in r["findings"])
    # AP recovery is now a supported procedure and runs clean on Rockwood.
    assert "ap_recovery" in r["supported_procedures"]
    assert r["ap_recovery"]["recovered"] == 0.0


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-q"]))
