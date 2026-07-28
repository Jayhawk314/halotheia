# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""reconstruct — an Apollo-shaped synthetic engagement with local labels.

The licensed casebook is not bundled, so this generates books and subledgers
with locally defined misstatements (tagged under ``_ms`` for grading) and clean
distractors. The exact label manifest has not been source-validated against a
specific casebook edition. Recall here is high by construction; real data needs
an ingestion adapter and separately maintained ground truth.
"""

from __future__ import annotations

import random
from datetime import date, timedelta

from noesis.audit.apollo import ANSWER_KEY
from noesis.audit.engagement import Engagement

FYE = date(2014, 12, 31)

_JE_ACCTS = ["Cash", "Accounts Payable", "Inventory", "Operating Expenses",
             "Prepaid Insurance", "Accrued Liabilities", "Cost of Goods Sold", "Wages Payable"]
_JE_MEMOS = ["vendor payment", "payroll run", "inventory receipt", "depreciation",
             "expense accrual", "customer receipt", "bank fee"]
_JE_USERS = ["ar_clerk", "ap_clerk", "payroll", "gl_batch"]


def _weekday(d: date) -> date:
    while d.weekday() >= 5:
        d += timedelta(days=1)
    return d


def _journal_entries() -> list[dict]:
    """~300 routine system entries + a few gray-area manuals + the seeded fraud."""
    rng = random.Random(42)
    jes = []
    for i in range(1500):  # routine, system-posted — log-uniform over whole decades => Benford
        amt = round(10 ** rng.uniform(1, 6) + rng.random(), 2)
        if amt % 1000 == 0:
            amt += 0.37
        d = _weekday(date(2014, rng.randint(1, 12), rng.randint(1, 27)))
        deb, cred = rng.sample(_JE_ACCTS, 2)
        jes.append({"id": f"JE{i:04d}", "date": d, "debit": deb, "credit": cred, "amount": amt,
                    "source": "system", "user": rng.choice(_JE_USERS), "memo": rng.choice(_JE_MEMOS), "_ms": None})
    for i, day in enumerate((27, 29, 30)):  # gray-area year-end manual reclasses (review, not fraud)
        jes.append({"id": f"JE{1500+i:04d}", "date": date(2014, 12, day),
                    "debit": "Operating Expenses", "credit": "Accrued Liabilities",
                    "amount": round(10 ** rng.uniform(3, 4.8) + 0.5, 2), "source": "manual",
                    "user": "gl_batch", "memo": "adjustment", "_ms": None})
    jes.append({  # JE-1: fictitious round-dollar revenue posted manually on a Sunday near year-end
        "id": "JE9999", "date": date(2014, 12, 28), "debit": "Accounts Receivable", "credit": "Sales",
        "amount": 250000, "source": "manual", "user": "cfo_override", "memo": "adjustment", "_ms": "JE-1",
    })
    return jes


def build_apollo() -> Engagement:
    subs: dict[str, object] = {}

    subs["sales"] = [  # AR-1: invoiced in-year, shipped after year-end (cutoff)
        {"id": "S-1001", "customer": "Mall Wart", "amount": 180000, "invoice": date(2014, 12, 29), "ship": date(2015, 1, 3), "_ms": "AR-1"},
        {"id": "S-1002", "customer": "Mall Wart", "amount": 95000, "invoice": date(2014, 12, 30), "ship": date(2015, 1, 5), "_ms": "AR-1"},
        {"id": "S-1003", "customer": "Shoe Fly", "amount": 42000, "invoice": date(2014, 12, 20), "ship": date(2014, 12, 22), "_ms": None},
        {"id": "S-1004", "customer": "Foot Locker", "amount": 60000, "invoice": date(2015, 1, 6), "ship": date(2015, 1, 7), "_ms": None},
    ]
    subs["returns"] = [  # AR-3: post-year-end return of an in-year sale, not accrued
        {"id": "R-1", "orig": date(2014, 12, 18), "return_date": date(2015, 1, 8), "amount": 22000, "accrued": False, "_ms": "AR-3"},
        {"id": "R-2", "orig": date(2014, 11, 2), "return_date": date(2014, 12, 3), "amount": 5000, "accrued": True, "_ms": None},
    ]
    subs["ar_allowance"] = {  # AR-2: allowance far below the aged requirement
        "buckets": {"current": 900000, "31_60": 120000, "61_90": 80000, "over_90": 260000},
        "reserve_rate": {"current": 0.005, "31_60": 0.03, "61_90": 0.10, "over_90": 0.50},
        "recorded_allowance": 45000, "_ms": "AR-2",
    }
    subs["prepaid"] = [  # PPD-1: not amortized
        {"policy": "General Liability", "total": 48000, "start": date(2014, 7, 1), "months": 12, "recorded_balance": 48000, "_ms": "PPD-1"},
        {"policy": "Property", "total": 24000, "start": date(2014, 10, 1), "months": 12, "recorded_balance": 18000, "_ms": None},
    ]
    subs["inventory"] = [  # INV-1: obsolete, unreserved
        {"sku": "OBS-9", "qty": 1200, "unit_cost": 35, "last_sale": date(2013, 2, 1), "reserved": False, "_ms": "INV-1"},
        {"sku": "RUN-1", "qty": 800, "unit_cost": 22, "last_sale": date(2014, 12, 10), "reserved": False, "_ms": None},
    ]
    subs["receiving"] = [  # INV-2: goods received after year-end but counted
        {"po": "PO-77", "received": date(2015, 1, 4), "amount": 64000, "in_count": True, "_ms": "INV-2"},
        {"po": "PO-70", "received": date(2014, 12, 28), "amount": 40000, "in_count": True, "_ms": None},
    ]
    subs["ap_subsequent"] = [  # AP-1: in-year invoice not in year-end payables
        {"vendor": "Leather Co", "amount": 78000, "invoice": date(2014, 12, 22), "in_yearend_ap": False, "_ms": "AP-1"},
        {"vendor": "Box Supply", "amount": 12000, "invoice": date(2015, 1, 9), "in_yearend_ap": False, "_ms": None},
    ]
    subs["payroll"] = [  # PR-1: period straddles year-end, accrual not booked
        {"period_start": date(2014, 12, 22), "period_end": date(2015, 1, 2), "gross": 210000, "recorded_accrual": 0, "_ms": "PR-1"},
        {"period_start": date(2014, 12, 8), "period_end": date(2014, 12, 19), "gross": 190000, "recorded_accrual": 190000, "_ms": None},
    ]
    subs["fixed_assets"] = [  # FA-1: under-depreciated; FA-2: disposed but still on the books
        {"asset": "Molding Machine", "cost": 500000, "salvage": 50000, "life": 10, "in_service": date(2011, 1, 1), "accdep_recorded": 140000, "disposed": False, "_ms": "FA-1"},
        {"asset": "Delivery Van", "cost": 40000, "salvage": 0, "life": 5, "in_service": date(2012, 1, 1), "accdep_recorded": 24000, "disposed": True, "_ms": "FA-2"},
        {"asset": "Office PCs", "cost": 30000, "salvage": 0, "life": 3, "in_service": date(2013, 1, 1), "accdep_recorded": 20000, "disposed": False, "_ms": None},
    ]
    subs["notes"] = [  # FIN-1: accrued interest not recorded
        {"note": "Bank Loan", "principal": 2000000, "rate": 0.06, "issue": date(2014, 1, 1), "interest_recorded": 40000, "_ms": "FIN-1"},
        {"note": "Equipment Note", "principal": 300000, "rate": 0.05, "issue": date(2014, 1, 1), "interest_recorded": 15000, "_ms": None},
    ]
    subs["bank_rec"] = {  # CASH-1: unresolved reconciling difference (cash overstated)
        "book_balance": 560000, "bank_balance": 548000, "deposits_in_transit": 30000,
        "outstanding_checks": 25000, "other": 0, "_ms": "CASH-1",
    }

    subs["ap_register"] = [  # paid-invoice register for the AP-recovery module
        {"id": 0, "vendor": "Leather Co", "invoice_no": "L-1001", "amount": 12000.0, "day": 15, "po_id": "PO1", "po_amount": 12500.0, "received": True, "_ms": None},
        {"id": 1, "vendor": "Box Supply", "invoice_no": "B-2002", "amount": 800.0, "day": 15, "po_id": "PO2", "po_amount": 900.0, "received": True, "_ms": None},
        {"id": 2, "vendor": "Rubber Inc", "invoice_no": "R-3003", "amount": 26000.0, "day": 60, "po_id": "PO3", "po_amount": 26000.0, "received": True, "_ms": None},
        {"id": 3, "vendor": "Glue Co", "invoice_no": "G-4004", "amount": 4200.0, "day": 90, "po_id": "PO4", "po_amount": 4300.0, "received": True, "_ms": None},
        {"id": 4, "vendor": "Laces Ltd", "invoice_no": "LA-5005", "amount": 1500.0, "day": 90, "po_id": "PO5", "po_amount": 1600.0, "received": True, "_ms": None},
        {"id": 5, "vendor": "Sole Supply", "invoice_no": "S-7001", "amount": 33000.0, "day": 80, "po_id": "PO7", "po_amount": 34000.0, "received": True, "_ms": None},
        {"id": 6, "vendor": "Dye Works", "invoice_no": "D-9001", "amount": 2100.0, "day": 250, "po_id": "PO8", "po_amount": 2200.0, "received": True, "_ms": None},
        # AP-2: same invoice paid on two checks (reformatted number) — a duplicate payment
        {"id": 7, "vendor": "Sole Supply", "invoice_no": "INV-7788", "amount": 45000.0, "day": 120, "po_id": "PO7788", "po_amount": 46000.0, "received": True, "_ms": "AP-2"},
        {"id": 8, "vendor": "Sole Supply", "invoice_no": "inv 7788", "amount": 45000.0, "day": 126, "po_id": "PO7788", "po_amount": 46000.0, "received": True, "_ms": "AP-2"},
        # AP-3: two sub-threshold payments, one vendor, one day, summing over the limit — a split
        {"id": 9, "vendor": "Quick Print", "invoice_no": "QP-8001", "amount": 3200.0, "day": 200, "po_id": None, "po_amount": None, "received": True, "_ms": "AP-3"},
        {"id": 10, "vendor": "Quick Print", "invoice_no": "QP-8002", "amount": 3400.0, "day": 200, "po_id": None, "po_amount": None, "received": True, "_ms": "AP-3"},
    ]

    subs["ar_confirmations"] = [  # recorded AR vs independent customer confirmations (CLASH)
        {"customer": "Mall Wart", "book_balance": 1200000, "confirmed": 1200000, "response": "agreed", "_ms": None},
        {"customer": "Foot Locker", "book_balance": 900000, "confirmed": 720000, "response": "exception", "_ms": "CONF-1"},
        {"customer": "Shoe Fly", "book_balance": 500000, "confirmed": None, "response": "no_reply", "_ms": None},
        {"customer": "Roberts Rentals", "book_balance": 400000, "confirmed": 400000, "response": "agreed", "_ms": None},
    ]
    subs["inventory_counts"] = [  # perpetual records vs physical count (CLASH)
        {"sku": "RUN-1", "perpetual_qty": 800, "counted_qty": 800, "unit_cost": 22, "_ms": None},
        {"sku": "OBS-9", "perpetual_qty": 1200, "counted_qty": 1200, "unit_cost": 35, "_ms": None},
        {"sku": "HIKE-3", "perpetual_qty": 500, "counted_qty": 420, "unit_cost": 48, "_ms": "COUNT-1"},
        {"sku": "SANDAL-2", "perpetual_qty": 300, "counted_qty": 300, "unit_cost": 15, "_ms": None},
    ]

    # Open subledgers that must agree to their GL control account.
    subs["ar_open"] = {"control": "Accounts Receivable", "_ms": None, "items": [
        {"customer": "Mall Wart", "balance": 1200000}, {"customer": "Foot Locker", "balance": 900000},
        {"customer": "Shoe Fly", "balance": 500000}, {"customer": "Roberts Rentals", "balance": 400000},
    ]}  # sums to 3,000,000 == AR control -> ties clean (no false positive)
    subs["ap_open"] = {"control": "Accounts Payable", "_ms": "TIE-1", "items": [
        {"vendor": "Leather Co", "balance": 620000}, {"vendor": "Rubber Inc", "balance": 540000},
        {"vendor": "Sole Supply", "balance": 400000},
    ]}  # sums to 1,560,000 vs AP control 1,600,000 -> $40,000 unreconciled (TIE-1)

    subs["journal_entries"] = _journal_entries()

    # Balanced trial balances (current + prior) so the debits=credits spine check
    # passes and the analytics module can compute year-over-year ratio drift.
    tb = {"Cash": 560000, "Accounts Receivable": 3000000, "Allowance for Doubtful Accounts": -45000,
          "Inventory": 2500000, "Prepaid Insurance": 66000, "Property Plant and Equipment": 800000,
          "Accounts Payable": -1600000, "Accrued Liabilities": -200000, "Notes Payable": -2300000,
          "Common Stock": -500000, "Sales": -12000000, "Cost of Goods Sold": 7000000,
          "Operating Expenses": 3200000}
    tb["Retained Earnings"] = -round(sum(tb.values()), 2)
    prior = {"Cash": 500000, "Accounts Receivable": 2400000, "Allowance for Doubtful Accounts": -180000,
             "Inventory": 2100000, "Prepaid Insurance": 60000, "Property Plant and Equipment": 850000,
             "Accounts Payable": -1400000, "Accrued Liabilities": -600000, "Notes Payable": -2300000,
             "Common Stock": -500000, "Sales": -10500000, "Cost of Goods Sold": 6600000,
             "Operating Expenses": 2900000}
    prior["Retained Earnings"] = -round(sum(prior.values()), 2)

    return Engagement(
        company="Apollo Shoes, Inc.", fye="2014-12-31", trial_balance=tb,
        prior_trial_balance=prior, subledgers=subs, answer_key=list(ANSWER_KEY), reconstructed=True,
    )
