# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""modules — the per-cycle audit procedures, as recompute/exception detectors.

Each detector reads the engagement's subledgers and returns findings. A finding
carries the ``misstatement_id`` of the record it flagged (or ``None`` — a false
positive) so ``grade`` can score it. The detectors decide *by real audit logic*
(cutoff dates, recomputed depreciation/interest/accrual, aged-allowance adequacy,
reconciliation residual); the ``_ms`` tag is read only for grading, never for the
decision.
"""

from __future__ import annotations

from datetime import date

DEFAULT_FYE = date(2014, 12, 31)


def _f(cycle: str, account: str, amount: float, desc: str, rec: dict | None,
       kind: str = "exception") -> dict:
    # kind="exception": a precise recompute finding (a false one is a false positive).
    # kind="risk": a screening indicator surfaced for review (not penalized as an FP).
    return {
        "cycle": cycle, "account": account, "amount": round(float(amount), 2),
        "description": desc, "misstatement_id": (rec or {}).get("_ms"), "kind": kind,
    }


def revenue_cutoff(s: dict, *, fye: date = DEFAULT_FYE) -> list[dict]:
    return [_f("revenue_ar", "Sales", r["amount"],
              f"Sale {r['id']} invoiced {r['invoice']} but shipped {r['ship']} (after year-end)", r)
            for r in s["sales"] if r["invoice"] <= fye < r["ship"]]


def sales_returns(s: dict, *, fye: date = DEFAULT_FYE) -> list[dict]:
    return [_f("revenue_ar", "Sales Returns", r["amount"],
              f"Return {r['id']} of in-year sale received {r['return_date']}, not accrued", r)
            for r in s["returns"] if r["orig"] <= fye < r["return_date"] and not r["accrued"]]


def allowance_adequacy(s: dict, *, tol: float = 1000.0) -> list[dict]:
    a = s["ar_allowance"]
    expected = sum(bal * a["reserve_rate"][b] for b, bal in a["buckets"].items())
    short = expected - a["recorded_allowance"]
    if short > tol:
        return [_f("revenue_ar", "Allowance for Doubtful Accounts", short,
                   f"Allowance ${a['recorded_allowance']:,.0f} vs aged requirement ${expected:,.0f}", a)]
    return []


def prepaid_amortization(
    s: dict, *, fye: date = DEFAULT_FYE, tol: float = 500.0,
) -> list[dict]:
    out = []
    for p in s["prepaid"]:
        elapsed = (fye - p["start"]).days
        frac = min(1.0, max(0.0, elapsed / (p["months"] * 30.44)))
        expected_balance = p["total"] * (1 - frac)
        over = p["recorded_balance"] - expected_balance
        if over > tol:
            out.append(_f("revenue_ar", "Prepaid Insurance", over,
                          f"{p['policy']} prepaid ${p['recorded_balance']:,.0f} vs amortized ${expected_balance:,.0f}", p))
    return out


def inventory_obsolescence(s: dict, *, fye: date = DEFAULT_FYE) -> list[dict]:
    return [_f("inventory", "Inventory", it["qty"] * it["unit_cost"],
              f"SKU {it['sku']} last sold {it['last_sale']}, {it['qty']} on hand, no reserve", it)
            for it in s["inventory"]
            if (fye - it["last_sale"]).days > 365 and it["qty"] > 0 and not it["reserved"]]


def inventory_cutoff(s: dict, *, fye: date = DEFAULT_FYE) -> list[dict]:
    return [_f("inventory", "Inventory", r["amount"],
              f"{r['po']} received {r['received']} (after year-end) but included in count", r)
            for r in s["receiving"] if r["received"] > fye and r["in_count"]]


def unrecorded_liabilities(s: dict, *, fye: date = DEFAULT_FYE) -> list[dict]:
    return [_f("payables", "Accounts Payable", p["amount"],
              f"{p['vendor']} invoice dated {p['invoice']} not in year-end payables", p)
            for p in s["ap_subsequent"] if p["invoice"] <= fye and not p["in_yearend_ap"]]


def payroll_accrual(
    s: dict, *, fye: date = DEFAULT_FYE, tol: float = 1000.0,
) -> list[dict]:
    out = []
    for pr in s["payroll"]:
        if pr["period_start"] <= fye < pr["period_end"]:
            total = (pr["period_end"] - pr["period_start"]).days + 1
            before = (fye - pr["period_start"]).days + 1
            expected = pr["gross"] * before / total
            if expected - pr["recorded_accrual"] > tol:
                out.append(_f("payroll", "Wages Payable", expected - pr["recorded_accrual"],
                              f"Straddling payroll: accrue ${expected:,.0f}, booked ${pr['recorded_accrual']:,.0f}", pr))
    return out


def fixed_assets(
    s: dict, *, fye: date = DEFAULT_FYE, tol: float = 1000.0,
) -> list[dict]:
    out = []
    for a in s["fixed_assets"]:
        if a["disposed"]:
            nbv = a["cost"] - a["accdep_recorded"]
            out.append(_f("fixed_assets", "Property Plant and Equipment", nbv,
                          f"{a['asset']} disposed but still on the register (NBV ${nbv:,.0f})", a))
            continue
        years = (fye - a["in_service"]).days / 365.25
        sl = min(years * (a["cost"] - a["salvage"]) / a["life"], a["cost"] - a["salvage"])
        if sl - a["accdep_recorded"] > tol:
            out.append(_f("fixed_assets", "Accumulated Depreciation", sl - a["accdep_recorded"],
                          f"{a['asset']} depreciation ${a['accdep_recorded']:,.0f} vs recomputed ${sl:,.0f}", a))
    return out


def interest_accrual(
    s: dict, *, fye: date = DEFAULT_FYE, tol: float = 1000.0,
) -> list[dict]:
    out = []
    for n in s["notes"]:
        start = max(n["issue"], date(fye.year, 1, 1))
        expected = n["principal"] * n["rate"] * (fye - start).days / 365
        if expected - n["interest_recorded"] > tol:
            out.append(_f("financing", "Interest Payable", expected - n["interest_recorded"],
                          f"{n['note']} interest accrue ${expected:,.0f}, booked ${n['interest_recorded']:,.0f}", n))
    return out


def bank_reconciliation(s: dict, *, tol: float = 100.0) -> list[dict]:
    b = s["bank_rec"]
    adjusted = b["bank_balance"] + b["deposits_in_transit"] - b["outstanding_checks"] + b["other"]
    residual = b["book_balance"] - adjusted
    if abs(residual) > tol:
        return [_f("cash", "Cash", residual,
                   f"Book ${b['book_balance']:,.0f} vs adjusted bank ${adjusted:,.0f}: ${residual:,.0f} unresolved", b)]
    return []


_TIE_SUBLEDGERS = ("ar_open", "ap_open")


def tb_subledger_ties(tb: dict, subs: dict, *, tol: float = 1.0) -> list[dict]:
    """Agree each control account to the sum of its open subledger detail."""
    out = []
    for key in _TIE_SUBLEDGERS:
        sl = subs.get(key)
        if not sl:
            continue
        total = sum(i["balance"] for i in sl["items"])
        control = abs(tb.get(sl["control"], 0))
        diff = control - total
        if abs(diff) > tol:
            cycle = "payables" if "Payable" in sl["control"] else "revenue_ar"
            out.append(_f(cycle, sl["control"], diff,
                          f"{sl['control']} control ${control:,.0f} does not agree to subledger "
                          f"${total:,.0f} (${diff:,.0f} unreconciled)", sl))
    return out


def trial_balance_integrity(tb: dict, *, tol: float = 1.0) -> list[dict]:
    total = sum(tb.values())
    if abs(total) > tol:
        return [_f("financial_statements", "Trial Balance", total,
                   f"Trial balance does not foot: net ${total:,.2f}", None)]
    return []


_SENSITIVE = {"Sales", "Revenue", "Allowance for Doubtful Accounts", "Sales Returns Reserve",
              "Reserve", "Deferred Revenue"}
_GENERIC_MEMO = {"", "adjustment", "adj", "reclass", "misc", "to correct", "per management"}
_ROUTINE_USERS = {"system", "ar_clerk", "ap_clerk", "payroll", "gl_batch"}


def journal_entry_tests(
    s: dict, *, fye: date = DEFAULT_FYE, risk_floor: int = 3,
) -> list[dict]:
    """SAS 99 / AU-C 240 journal-entry testing: score each entry's red flags.

    Round-dollar, weekend/holiday, manual (not system), posted to a sensitive
    account, near year-end, generic memo, unusual user. Entries at or above the
    risk floor are surfaced for review (risk findings); a seeded fraudulent entry
    scores on nearly every flag.
    """
    out = []
    for e in s.get("journal_entries", []):
        flags = []
        amt = e["amount"]
        if amt % 1000 == 0:
            flags.append("round-dollar")
        if e["date"].weekday() >= 5:
            flags.append("weekend")
        if e["source"] != "system":
            flags.append("manual")
        if e["debit"] in _SENSITIVE or e["credit"] in _SENSITIVE:
            flags.append("sensitive-account")
        if abs((fye - e["date"]).days) <= 5:
            flags.append("near-year-end")
        if e.get("memo", "").strip().lower() in _GENERIC_MEMO:
            flags.append("generic-memo")
        if e.get("user", "system") not in _ROUTINE_USERS:
            flags.append("unusual-user")
        if len(flags) >= risk_floor:
            out.append(_f("journal_entries", f"{e['debit']}/{e['credit']}", amt,
                          f"JE {e['id']} risk flags: {', '.join(flags)}", e, kind="risk"))
    return out


_CURRENT_ASSETS = {"Cash", "Accounts Receivable", "Allowance for Doubtful Accounts",
                   "Inventory", "Prepaid Insurance"}
_CURRENT_LIABS = {"Accounts Payable", "Accrued Liabilities"}


def _sum(tb: dict, accounts: set) -> float:
    return sum(v for k, v in tb.items() if k in accounts)


def analytical_review(cur: dict, prior: dict) -> list[dict]:
    """Ratio analysis vs prior year — flag material swings that point at a cycle."""
    out = []
    gm_c = (-cur["Sales"] - cur["Cost of Goods Sold"]) / -cur["Sales"]
    gm_p = (-prior["Sales"] - prior["Cost of Goods Sold"]) / -prior["Sales"]
    if gm_c - gm_p > 0.03:
        out.append(_f("revenue_ar", "Gross Margin", (gm_c - gm_p) * 100,
                      f"Gross margin rose {(gm_c-gm_p)*100:.1f}pp ({gm_p*100:.1f}%->{gm_c*100:.1f}%) — revenue overstatement risk", None, "risk"))

    dso_c = cur["Accounts Receivable"] / -cur["Sales"] * 365
    dso_p = prior["Accounts Receivable"] / -prior["Sales"] * 365
    if dso_c - dso_p > 5:
        out.append(_f("revenue_ar", "Days Sales Outstanding", dso_c - dso_p,
                      f"DSO up {dso_c-dso_p:.0f} days ({dso_p:.0f}->{dso_c:.0f}) — receivable collectibility/cutoff risk", None, "risk"))

    alw_c = -cur["Allowance for Doubtful Accounts"] / cur["Accounts Receivable"]
    alw_p = -prior["Allowance for Doubtful Accounts"] / prior["Accounts Receivable"]
    if alw_p - alw_c > 0.02:
        out.append(_f("revenue_ar", "Allowance Ratio", (alw_p - alw_c) * 100,
                      f"Allowance/AR fell {(alw_p-alw_c)*100:.1f}pp ({alw_p*100:.1f}%->{alw_c*100:.1f}%) — under-reserved", None, "risk"))

    cr_c = _sum(cur, _CURRENT_ASSETS) / -_sum(cur, _CURRENT_LIABS)
    cr_p = _sum(prior, _CURRENT_ASSETS) / -_sum(prior, _CURRENT_LIABS)
    if cr_c - cr_p > 0.3:
        out.append(_f("payables", "Current Ratio", cr_c - cr_p,
                      f"Current ratio rose {cr_p:.2f}->{cr_c:.2f} — liabilities may be understated", None, "risk"))

    turn_c = cur["Cost of Goods Sold"] / cur["Inventory"]
    turn_p = prior["Cost of Goods Sold"] / prior["Inventory"]
    if turn_p - turn_c > 0.2:
        out.append(_f("inventory", "Inventory Turnover", turn_p - turn_c,
                      f"Inventory turnover fell {turn_p:.2f}->{turn_c:.2f} — obsolescence risk", None, "risk"))
    return out


def benford_first_digit(s: dict) -> dict:
    """Benford's-Law conformity of journal-entry amounts (Nigrini MAD)."""
    from math import log10
    digits = [int(str(abs(e["amount"])).lstrip("0.")[0]) for e in s.get("journal_entries", [])
              if abs(e["amount"]) >= 1]
    digits = [d for d in digits if 1 <= d <= 9]
    n = len(digits)
    expected = {d: log10(1 + 1 / d) for d in range(1, 10)}
    observed = {d: digits.count(d) / n for d in range(1, 10)} if n else {}
    mad = sum(abs(observed.get(d, 0) - expected[d]) for d in range(1, 10)) / 9 if n else None
    verdict = None
    if mad is not None:
        verdict = ("close conformity" if mad < 0.006 else "acceptable" if mad < 0.012
                   else "marginal" if mad < 0.015 else "nonconformity")
    return {"n": n, "mad": mad, "verdict": verdict}


def ar_confirmations(s: dict, *, tol: float = 100.0) -> list[dict]:
    """Agree recorded receivables to independent customer confirmations (a CLASH).

    A returned confirmation that disputes the balance is an exception; a non-reply
    is surfaced for review (alternative procedures required), not a conclusion.
    """
    out = []
    for c in s.get("ar_confirmations", []):
        if c["response"] == "exception" and c.get("confirmed") is not None:
            diff = c["book_balance"] - c["confirmed"]
            if abs(diff) > tol:
                out.append(_f("revenue_ar", "Accounts Receivable", diff,
                              f"{c['customer']} confirmed ${c['confirmed']:,.0f} vs recorded "
                              f"${c['book_balance']:,.0f} (${diff:,.0f} disputed)", c))
        elif c["response"] == "no_reply":
            out.append(_f("revenue_ar", "Accounts Receivable", c["book_balance"],
                          f"{c['customer']} no reply to confirmation — alternative procedures required",
                          c, kind="risk"))
    return out


def inventory_count(s: dict, *, tol_qty: int = 0) -> list[dict]:
    """Agree the perpetual inventory to the physical count (a CLASH)."""
    out = []
    for it in s.get("inventory_counts", []):
        diff = it["perpetual_qty"] - it["counted_qty"]
        if abs(diff) > tol_qty:
            out.append(_f("inventory", "Inventory", diff * it["unit_cost"],
                          f"SKU {it['sku']} perpetual {it['perpetual_qty']} vs count "
                          f"{it['counted_qty']} ({diff:+d} units)", it))
    return out


# All cycle detectors that read subledgers.
DETECTORS = (
    revenue_cutoff, sales_returns, allowance_adequacy, prepaid_amortization,
    ar_confirmations, inventory_obsolescence, inventory_cutoff, inventory_count,
    unrecorded_liabilities, payroll_accrual, fixed_assets, interest_accrual,
    bank_reconciliation,
)

FYE_DETECTORS = {
    revenue_cutoff, sales_returns, prepaid_amortization, inventory_obsolescence,
    inventory_cutoff, unrecorded_liabilities, payroll_accrual, fixed_assets,
    interest_accrual,
}
