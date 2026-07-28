# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""A transparent, *fair* ACL/IDEA-equivalent AP script, for head-to-head honesty.

We cannot run the proprietary ACL product, so this reimplements — in plain,
inspectable Python — the checks a competent auditor actually scripts in ACL/IDEA
for accounts payable. It is deliberately made STRONG (not a strawman): it includes
the transitive three-way match, so the baseline is not handicapped on the very
chain-break case noesi highlights. The point is to see what noesi's *structural*
engine (relational twins, directed cycles, fused per-entity belief) catches that a
good per-record/per-join script does not — and, honestly, what the script catches
that noesi does not.

Each check emits a canonical ``SeamVerdict`` whose evidence carries the relevant
record ids, so the same blind-injection manifest scores both engines identically.
This is a comparison of *approach* on one dataset; it is not a claim about the ACL
product's maturity, coverage, scale, or support, all of which exceed noesi's.
"""

from __future__ import annotations

from collections import defaultdict

from noesis.seam.verdict import SeamVerdict


_DOMAIN = "rockwood_acl_baseline"
_POLICY = "acl.ap_script_v1"


def _records(tables: dict, name: str) -> list[dict]:
    table = tables.get(name)
    return list(getattr(table, "records", table) or ()) if table is not None else []


def _num(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return round(float(value), 2)


def _v(key: tuple, reason: str, evidence: dict) -> SeamVerdict:
    return SeamVerdict(
        domain=_DOMAIN, key=key, verdict="TENSION", policy=_POLICY,
        sources=("acl_ap_script", "client_records"), score=None,
        reason=reason, evidence=evidence,
    )


def duplicate_payments(tables: dict) -> list[SeamVerdict]:
    """ACL: SUMMARIZE payments ON vendor, invoice, amount; keep COUNT > 1."""
    groups: dict[tuple, list[dict]] = defaultdict(list)
    for row in _records(tables, "Payments"):
        amt = _num(row.get("payment_amount"))
        key = (row.get("vendor_number"), row.get("voucher_number"), amt)
        if all(k not in (None, "") for k in key):
            groups[key].append(row)
    out = []
    for (vendor, voucher, amt), rows in groups.items():
        if len(rows) > 1:
            ids = [str(r.get("payment_number")) for r in rows]
            out.append(_v(
                ("acl_duplicate", vendor, voucher, amt),
                f"duplicate payment: vendor {vendor} voucher {voucher} amount "
                f"{amt} paid {len(rows)} times",
                {"check": "duplicate_payment", "payment_numbers": ids,
                 "vendor_number": vendor, "voucher_number": voucher},
            ))
    return out


def three_way_match(tables: dict) -> list[SeamVerdict]:
    """ACL: JOIN payment->voucher->PO; flag any broken link (transitive)."""
    vouchers = {str(r["voucher_number"]): r for r in _records(tables, "Vouchers")
                if r.get("voucher_number")}
    pos = {str(r["po_number"]): r for r in _records(tables, "Purchase_orders")
           if r.get("po_number")}
    out = []
    for pay in _records(tables, "Payments"):
        pnum = str(pay.get("payment_number") or "")
        voucher = vouchers.get(str(pay.get("voucher_number") or ""))
        po = pos.get(str(voucher.get("po_number") or "")) if voucher else None
        if voucher is None or po is None:
            missing = "voucher" if voucher is None else "purchase order"
            out.append(_v(
                ("acl_three_way_match", pnum),
                f"payment {pnum} fails three-way match: no {missing} on the join",
                {"check": "three_way_match", "payment_number": pnum,
                 "voucher_number": pay.get("voucher_number")},
            ))
    return out


def voucher_overbill(tables: dict, tol: float = 0.02) -> list[SeamVerdict]:
    """ACL: JOIN voucher->PO; flag voucher_amount > po_amount*(1+tol)."""
    pos = {str(r["po_number"]): _num(r.get("po_amount"))
           for r in _records(tables, "Purchase_orders") if r.get("po_number")}
    out = []
    for v in _records(tables, "Vouchers"):
        va = _num(v.get("voucher_amount"))
        pa = pos.get(str(v.get("po_number") or ""))
        if va is not None and pa not in (None, 0) and va > pa * (1 + tol):
            out.append(_v(
                ("acl_overbill", str(v.get("voucher_number"))),
                f"voucher {v.get('voucher_number')} billed {va} exceeds PO {pa}",
                {"check": "voucher_overbill", "voucher_number": v.get("voucher_number"),
                 "voucher_amount": va, "po_amount": pa},
            ))
    return out


def payment_voucher_mismatch(tables: dict, tol: float = 0.02) -> list[SeamVerdict]:
    """ACL: JOIN payment->voucher; flag |paid - billed| beyond tolerance."""
    vouchers = {str(r["voucher_number"]): _num(r.get("voucher_amount"))
                for r in _records(tables, "Vouchers") if r.get("voucher_number")}
    out = []
    for pay in _records(tables, "Payments"):
        paid = _num(pay.get("payment_amount"))
        billed = vouchers.get(str(pay.get("voucher_number") or ""))
        if paid is not None and billed not in (None, 0):
            diff = abs(paid - billed) / abs(billed)
            if diff > tol:
                out.append(_v(
                    ("acl_amount_mismatch", str(pay.get("payment_number"))),
                    f"payment {pay.get('payment_number')} paid {paid} vs voucher "
                    f"{billed} ({diff:.1%})",
                    {"check": "payment_voucher_mismatch",
                     "payment_number": pay.get("payment_number"),
                     "payment_amount": paid, "voucher_amount": billed},
                ))
    return out


def segregation_of_duties(tables: dict, discriminating_max: float = 0.10) -> list[SeamVerdict]:
    """ACL: flag same-creator-and-approver payments — but only when that is the
    exception, not the norm. A competent auditor does not file thousands of
    self-approval exceptions when the whole population self-approves; that is a
    control-design observation, so we suppress per-row findings above a threshold.
    """
    payments = _records(tables, "Payments")
    self_approved = [
        p for p in payments
        if p.get("created_by") and p.get("created_by") == p.get("approved_by")
    ]
    rate = len(self_approved) / len(payments) if payments else 0.0
    if not (0 < rate <= discriminating_max):
        return []  # corpus-wide (or absent): a control-design note, not row exceptions
    return [
        _v(
            ("acl_sod", str(pay.get("payment_number"))),
            f"payment {pay.get('payment_number')} created and approved by "
            f"{pay.get('created_by')}",
            {"check": "segregation_of_duties",
             "payment_number": pay.get("payment_number"),
             "actor": pay.get("created_by")},
        )
        for pay in self_approved
    ]


def run_acl_baseline(tables: dict, tol: float = 0.02) -> list[SeamVerdict]:
    """Run the full fair ACL-equivalent AP script."""
    return (
        duplicate_payments(tables)
        + three_way_match(tables)
        + voucher_overbill(tables, tol)
        + payment_voucher_mismatch(tables, tol)
        + segregation_of_duties(tables)
    )
