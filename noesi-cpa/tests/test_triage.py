# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""Two-batch structural triage: composition logic sorts the population."""

from datetime import date
from time import perf_counter
from types import SimpleNamespace as NS

from noesis.audit.triage import triage_disbursements


def table(records):
    return NS(records=records)


def _po(n, amount=100.0, day=1):
    return {
        "po_number": f"PO{n}", "vendor_number": f"V{n}",
        "po_amount": amount, "po_date": date(2026, 1, day),
    }


def _voucher(n, amount=100.0, day=2):
    return {
        "voucher_number": f"VO{n}", "po_number": f"PO{n}",
        "vendor_number": f"V{n}", "voucher_amount": amount,
        "voucher_date": date(2026, 1, day),
    }


def _payment(n, voucher="", amount=100.0, day=3):
    return {
        "payment_number": f"P{n}",
        "voucher_number": voucher or f"VO{n}",
        "vendor_number": f"V{n}", "payment_amount": amount,
        "payment_date": date(2026, 1, day),
    }


def _tables(pos, vouchers, payments):
    return {
        "Purchase_orders": table(pos),
        "Vouchers": table(vouchers),
        "Payments": table(payments),
    }


def test_clean_chain_is_cleared_and_sealed():
    tables = _tables([_po(1)], [_voucher(1)], [_payment(1)])
    result = triage_disbursements(tables)
    assert result.komposos_invoked is True
    assert result.stats == {
        "population": 1, "cleared": 1, "research": 0,
        "research_pct": 0.0, "coverage_pct": 100.0, "komposos_invoked": True,
    }
    assert result.cleared[0]["composition"] == "PO1->VO1->P1"
    assert result.cleared[0]["composite_confidence"] == 1.0
    receipt = result.cleared_receipt()
    assert receipt.verdict == "AGREE"
    assert receipt.evidence["cleared_seal"] == result.cleared_seal
    assert len(receipt.receipt_id) == 64
    assert len(result.batch_receipt) == 64


def test_broken_spine_routes_to_research_as_orphan():
    tables = _tables(
        [_po(1)], [_voucher(1)],
        [_payment(1), _payment(9, voucher="VO_MISSING")],
    )
    result = triage_disbursements(tables)
    assert result.stats["cleared"] == 1
    assert result.stats["research"] == 1
    orphan = result.research[0]
    assert orphan.verdict == "ORPHAN"
    assert orphan.evidence["finding_class"] == "EXPECTED_BUT_MISSING"
    assert orphan.evidence["graph_path"][1] == "voucher:MISSING"
    assert len(orphan.receipt_id) == 64


def test_incoherent_composite_routes_to_research_as_clash():
    # Voucher billed 200 but payment 100 -> composite closes but does not commute.
    tables = _tables(
        [_po(1, amount=100.0)],
        [_voucher(1, amount=200.0)],
        [_payment(1, amount=100.0)],
    )
    result = triage_disbursements(tables)
    assert result.stats["cleared"] == 0
    assert result.stats["research"] == 1
    clash = result.research[0]
    assert clash.verdict == "CLASH"
    assert clash.evidence["finding_class"] == "STRUCTURAL_ANOMALY"
    assert "amount differs" in clash.reason
    assert len(clash.evidence["source_rows"]) == 3


def test_triage_scales_linearly_via_precomputed_closure():
    # Composition closure is one O(V+E) pass, not a BFS per payment. 10k payments
    # with every 50th chain broken must resolve correctly and quickly; a regression
    # to the per-payment quadratic form would blow far past this bound.
    n = 10000
    pos = [{"po_number": f"PO{i}", "vendor_number": f"V{i % 300}",
            "po_amount": 100.0} for i in range(n)]
    vouchers = [{"voucher_number": f"VO{i}", "po_number": f"PO{i}",
                 "vendor_number": f"V{i % 300}", "voucher_amount": 100.0}
                for i in range(n)]
    payments = [{"payment_number": f"P{i}",
                 "voucher_number": "GONE" if i % 50 == 0 else f"VO{i}",
                 "vendor_number": f"V{i % 300}", "payment_amount": 100.0}
                for i in range(n)]
    tables = {"Purchase_orders": table(pos), "Vouchers": table(vouchers),
              "Payments": table(payments)}

    start = perf_counter()
    result = triage_disbursements(tables)
    elapsed = perf_counter() - start

    assert result.komposos_invoked is True
    assert result.stats["population"] == n
    assert result.stats["research"] == n // 50      # every 50th chain broken
    assert result.stats["cleared"] == n - n // 50
    assert elapsed < 8.0, f"triage took {elapsed:.1f}s — possible quadratic regression"


def test_batch_receipt_changes_when_a_composition_moves_batch():
    clean = triage_disbursements(_tables([_po(1)], [_voucher(1)], [_payment(1)]))
    broken = triage_disbursements(
        _tables([_po(1)], [_voucher(1)], [_payment(1, voucher="VO_MISSING")])
    )
    assert clean.batch_receipt != broken.batch_receipt
