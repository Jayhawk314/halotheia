# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""closure — extend the disbursement composite past payment to bank and GL.

Triage closes ``PO -> voucher -> payment``; the money isn't audited until it
clears the **bank** and posts to the **general ledger** in the right period. When a
client supplies a bank/cash-disbursements feed and GL lines, this runs the
deterministic reconciliations Codex's roadmap calls for:

* every payment is **cleared through the bank** (present, and the amount agrees);
* every payment is **posted to the GL**, in the **correct period** (cutoff), and a
  GL line ties to the payment amount;
* every **bank disbursement** traces to a recorded payment (no unrecorded outflows).

These are *proved* differences (deterministic joins), not structural heuristics, so
they are EXPECTED_BUT_MISSING (evidence gaps) or CLASH (reconciliation exceptions),
never conjecture. What the data cannot support is **refused**, first-class: with no
bank feed there is no clearing test; with no GL there is no posting test; and the
subledger-to-GL **balance** tie is refused outright because it needs AP-control
account balances, not the flow data here — we do not fake a tie-out.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import date

from noesis.audit.structural import _id, _number, _records, _ref, content_hash
from noesis.seam.verdict import SeamVerdict

_DOMAIN = "rockwood_closure"


def _period(value) -> str | None:
    return f"{value.year:04d}-{value.month:02d}" if isinstance(value, date) else None


def _refuse(procedure: str, reason: str, cycle: str) -> dict:
    return {"finding_class": "REFUSAL", "procedure": procedure,
            "reason": reason, "cycle": cycle}


def _verdict(key, verdict, policy, sources, score, reason, finding_class,
             evidence, cycle) -> SeamVerdict:
    return SeamVerdict(
        domain=_DOMAIN, key=key, verdict=verdict, policy=policy, sources=sources,
        score=score, reason=reason,
        evidence={"finding_class": finding_class, "cycle": cycle, **evidence},
    )


def bank_gl_closure(tables: dict, *, amount_tolerance: float = 0.02) -> dict:
    """Reconcile payment -> bank and payment -> GL where the data supports it."""
    payments = _records(tables, "Payments")
    bank = _records(tables, "Bank")
    gl = _records(tables, "GL")
    has_bank = bool(bank)
    has_gl = bool(gl)

    findings: list[SeamVerdict] = []
    refusals: list[dict] = []
    if not has_bank:
        refusals.append(_refuse(
            "bank_clearing", "no bank / cash-disbursements feed provided; "
            "payment-to-bank clearing cannot be tested", "cash"))
    if not has_gl:
        refusals.append(_refuse(
            "gl_posting", "no general-ledger file provided; payment-to-GL posting "
            "and period cannot be tested", "financial_statements"))
    # The subledger-to-GL balance tie needs AP-control account balances, not the
    # flow data here; refuse rather than fake it.
    refusals.append(_refuse(
        "subledger_gl_balance_tie", "AP subledger-to-GL control-account balance tie "
        "needs period-end control balances, not supplied", "financial_statements"))

    bank_by_payment: dict[str, tuple[int, dict]] = {}
    for idx, b in enumerate(bank, 1):
        pn = str(b.get("payment_number") or "")
        if pn:
            bank_by_payment[pn] = (idx, b)
    gl_by_ref: dict[str, list[tuple[int, dict]]] = defaultdict(list)
    for idx, row in enumerate(gl, 1):
        ref = str(row.get("reference") or "")
        if ref:
            gl_by_ref[ref].append((idx, row))

    bank_matched = gl_matched = clearing_exceptions = posting_exceptions = 0
    for i, payment in enumerate(payments, 1):
        pnum = str(payment.get("payment_number") or "")
        if not pnum:
            continue
        paid = _number(payment.get("payment_amount"))
        pdate = payment.get("payment_date")
        vnum = str(payment.get("voucher_number") or "")
        pay_ref = _ref("Payments", i, payment, "payment_number")

        if has_bank:
            match = bank_by_payment.get(pnum)
            if match is None:
                clearing_exceptions += 1
                findings.append(_verdict(
                    ("bank_clearing", pnum), "ORPHAN", "closure.bank_clearing_v1",
                    (f"Payments:{i}",), paid,
                    f"payment {pnum} does not appear in the bank feed — not cleared",
                    "EXPECTED_BUT_MISSING",
                    {"graph_path": [_id("payment", pnum), "bank:MISSING"],
                     "source_rows": [pay_ref.to_dict()],
                     "limits": "a payment absent from the bank feed may be uncleared, "
                               "timing, or a data gap — it requires review, not an "
                               "allegation."}, "cash"))
            else:
                bank_matched += 1
                bidx, b = match
                bank_amt = _number(b.get("amount"))
                if paid is not None and bank_amt not in (None, 0) and (
                        abs(paid - bank_amt) / abs(bank_amt) > amount_tolerance):
                    clearing_exceptions += 1
                    bref = _ref("Bank", bidx, b, "bank_txn_id")
                    findings.append(_verdict(
                        ("bank_clearing", pnum), "CLASH", "closure.bank_clearing_v1",
                        (f"Payments:{i}", "Bank"), paid,
                        f"payment {pnum} {paid} does not match bank {bank_amt}",
                        "PROVED_EXCEPTION",
                        {"payment_amount": paid, "bank_amount": bank_amt,
                         "source_rows": [pay_ref.to_dict(), bref.to_dict()],
                         "limits": "an amount difference between payment and bank is a "
                                   "reconciliation exception to investigate."}, "cash"))

        if has_gl:
            entries = gl_by_ref.get(pnum) or gl_by_ref.get(vnum)
            if not entries:
                posting_exceptions += 1
                findings.append(_verdict(
                    ("gl_posting", pnum), "ORPHAN", "closure.gl_posting_v1",
                    (f"Payments:{i}",), paid,
                    f"payment {pnum} is not posted to the general ledger",
                    "EXPECTED_BUT_MISSING",
                    {"graph_path": [_id("payment", pnum), "gl:MISSING"],
                     "source_rows": [pay_ref.to_dict()],
                     "limits": "a payment with no GL posting is an evidence gap to "
                               "resolve, not a proved misstatement."}, "financial_statements"))
                continue
            gidx, gentry = entries[0]
            gref = _ref("GL", gidx, gentry, "gl_entry_id")
            g_period = _period(gentry.get("gl_date"))
            p_period = _period(pdate)
            if g_period and p_period and g_period != p_period:
                posting_exceptions += 1
                findings.append(_verdict(
                    ("gl_period", pnum), "CLASH", "closure.gl_period_v1",
                    (f"Payments:{i}", "GL"), paid,
                    f"payment {pnum} paid in {p_period} but posted to GL in {g_period}",
                    "PROVED_EXCEPTION",
                    {"payment_period": p_period, "gl_period": g_period,
                     "source_rows": [pay_ref.to_dict(), gref.to_dict()],
                     "limits": "a period difference is a cutoff exception to review."}, "financial_statements"))
            elif paid is not None and not any(
                    _number(e.get("amount")) is not None
                    and abs(abs(_number(e.get("amount"))) - paid) <= max(0.01, amount_tolerance * paid)
                    for _, e in entries):
                posting_exceptions += 1
                findings.append(_verdict(
                    ("gl_amount", pnum), "CLASH", "closure.gl_posting_v1",
                    (f"Payments:{i}", "GL"), paid,
                    f"payment {pnum} {paid} has no GL line matching the amount",
                    "PROVED_EXCEPTION",
                    {"payment_amount": paid,
                     "gl_amounts": [_number(e.get("amount")) for _, e in entries],
                     "source_rows": [pay_ref.to_dict(), gref.to_dict()],
                     "limits": "a GL posting whose amount does not tie to the payment "
                               "is a reconciliation exception."}, "financial_statements"))
            else:
                gl_matched += 1

    # Bank disbursements with no recorded payment — unrecorded outflows.
    orphan_bank = 0
    if has_bank:
        recorded = {str(p.get("payment_number")) for p in payments}
        for j, b in enumerate(bank, 1):
            bpn = str(b.get("payment_number") or "")
            if bpn and bpn not in recorded:
                orphan_bank += 1
                bref = _ref("Bank", j, b, "bank_txn_id")
                findings.append(_verdict(
                    ("bank_unrecorded", bpn or f"row-{j}"), "ORPHAN",
                    "closure.bank_unrecorded_v1", ("Bank",), _number(b.get("amount")),
                    f"bank disbursement {bpn} has no recorded payment",
                    "EXPECTED_BUT_MISSING",
                    {"graph_path": ["bank:" + bpn, "payment:MISSING"],
                     "source_rows": [bref.to_dict()],
                     "limits": "an outflow with no recorded payment is a completeness "
                               "concern to investigate."}, "cash"))

    population = len(payments)
    stats = {
        "population": population,
        "bank_present": has_bank, "gl_present": has_gl,
        "bank_matched": bank_matched, "gl_matched": gl_matched,
        "clearing_exceptions": clearing_exceptions,
        "posting_exceptions": posting_exceptions,
        "unrecorded_bank_outflows": orphan_bank,
        "closed_to_gl_pct": round(100 * gl_matched / population, 3)
        if population and has_gl else None,
    }
    return {"findings": findings, "stats": stats, "refusals": refusals}
