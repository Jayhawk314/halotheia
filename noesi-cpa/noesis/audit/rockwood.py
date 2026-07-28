# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""rockwood — map the Rockwood whole-company ACL corpus into an Engagement.

Rockwood is a real (tutorial) company with 19 linked tables — customers,
vendors, inventory, sales orders, shipments, invoices, purchase orders,
vouchers, payments, payroll, employees — but **no answer key**. So this adapter
does not manufacture precision/recall. It does three honest things:

1. **Map** every project table into an :class:`Engagement` container, keyed by
   canonical subledger names, with ``answer_key=[]`` and ``reconstructed=False``.
2. **Report coverage**: per table, rows and any native columns the reader
   refused; and per audit procedure, whether Rockwood's fields support it or it
   is refused (the Apollo recompute detectors need a GL trial balance and seeded
   labels Rockwood does not have).
3. **Run the checks Rockwood does support without labels** — referential
   integrity across the subledgers (the seam thesis applied to a whole company:
   a child record whose foreign key has no parent master is an ORPHAN). Each
   orphan is a canonical :class:`~noesis.seam.verdict.SeamVerdict`.
"""

from __future__ import annotations

from dataclasses import dataclass

from noesis.audit.acl import AclLayoutError, read_project_table
from noesis.audit.engagement import Engagement
from noesis.ap.checks import duplicates, overbills
from noesis.ap.model import Record
from noesis.ap.verdicts import to_verdict as ap_to_verdict
from noesis.seam.verdict import SeamVerdict

# Project table -> canonical subledger key in the Engagement.
_SUBLEDGERS = {
    "Customers": "customers", "Vendors": "vendors", "Inventory": "inventory",
    "Sales_orders": "sales_orders", "Sales_orders_items": "sales_order_items",
    "Shipments": "shipments", "Shipments_items": "shipment_items",
    "Invoices": "invoices", "Purchase_orders": "purchase_orders",
    "Purchase_orders_items": "po_items", "Vouchers": "vouchers",
    "Vouchers_items": "voucher_items", "Payments": "payments",
    "Payroll": "payroll", "Payroll_details": "payroll_details",
    "Employees": "employees", "Authorizations": "authorizations",
}


@dataclass(frozen=True)
class Join:
    """One foreign-key relationship the seam check enforces."""
    child: str          # child project table
    child_key: str      # foreign-key field on the child
    parent: str         # parent (master) project table
    parent_key: str     # primary-key field on the parent
    child_pk: str       # the child's own identifying field (for the receipt key)
    amount: str | None = None   # optional value field, used as the verdict score


# The referential-integrity seams Rockwood's schema supports.
JOINS = (
    Join("Invoices", "customer_number", "Customers", "customer_number", "invoice_number", "invoice_amount"),
    Join("Invoices", "so_number", "Sales_orders", "so_number", "invoice_number", "invoice_amount"),
    Join("Shipments", "customer_number", "Customers", "customer_number", "shipping_number", "items_shipped"),
    Join("Shipments", "so_number", "Sales_orders", "so_number", "shipping_number", "items_shipped"),
    Join("Sales_orders", "customer_number", "Customers", "customer_number", "so_number", "sales_order_amount"),
    Join("Payments", "vendor_number", "Vendors", "vendor_number", "payment_number", "payment_amount"),
    Join("Payments", "voucher_number", "Vouchers", "voucher_number", "payment_number", "payment_amount"),
    Join("Vouchers", "vendor_number", "Vendors", "vendor_number", "voucher_number", "voucher_amount"),
    Join("Vouchers", "po_number", "Purchase_orders", "po_number", "voucher_number", "voucher_amount"),
    Join("Purchase_orders", "vendor_number", "Vendors", "vendor_number", "po_number", "po_amount"),
    Join("Sales_orders_items", "inventory_number", "Inventory", "inventory_number", "so_number", "total_amount"),
    Join("Purchase_orders_items", "inventory_number", "Inventory", "inventory_number", "po_number", "unit_cost"),
    Join("Shipments_items", "inventory_number", "Inventory", "inventory_number", "shipping_number", "ship_quantity"),
    Join("Payroll_details", "employee_number", "Employees", "employee_number", "pay_period", "net_pay"),
)

# Procedures that need a GL trial balance and/or seeded labels Rockwood lacks.
_REFUSED_PROCEDURES = {
    "recompute_exceptions": "no general-ledger trial balance in the corpus; the "
        "Apollo depreciation/accrual/allowance recomputes have nothing to tie to",
    "precision_recall": "no independent answer key; unlabeled books can produce "
        "exceptions and receipts but not a graded accuracy score",
}


def _score(x: object) -> float | None:
    from math import isfinite
    if isinstance(x, bool) or not isinstance(x, (int, float)):
        return None
    return round(abs(x), 2) if isfinite(x) else None


def orphan_verdicts(child_records: list[dict], parent_keys: set, join: Join) -> list[SeamVerdict]:
    """ORPHAN for every child row whose foreign key has no parent master (pure)."""
    out: list[SeamVerdict] = []
    for r in child_records:
        fk = r.get(join.child_key)
        if fk is None or fk in parent_keys:
            continue
        out.append(SeamVerdict(
            domain="rockwood",
            key=(f"{join.child}.{join.child_key}->{join.parent}", r.get(join.child_pk) or "", fk),
            verdict="ORPHAN",
            policy="rockwood.referential_integrity_v1",
            sources=(join.child,),
            score=_score(r.get(join.amount)) if join.amount else None,
            reason=f"{join.child} {r.get(join.child_pk)} references {join.child_key}={fk} "
                   f"with no matching {join.parent}.{join.parent_key}",
            evidence={
                "child_table": join.child, "child_pk": r.get(join.child_pk),
                "foreign_key": join.child_key, "missing_value": fk,
                "parent_table": join.parent,
                "amount": r.get(join.amount) if join.amount else None,
                "parameters": {
                    "check": "referential_integrity",
                    "join": f"{join.child}.{join.child_key}->{join.parent}.{join.parent_key}",
                },
            },
        ))
    return out


def read_tables(acl_path: str) -> dict:
    """Read every mapped Rockwood project table; skip any the reader refuses."""
    tables: dict = {}
    for project_name in _SUBLEDGERS:
        try:
            tables[project_name] = read_project_table(acl_path, project_name)
        except (AclLayoutError, FileNotFoundError):
            continue
    return tables


def build_engagement(acl_path: str, *, fye: str | None = None) -> Engagement:
    """Map the Rockwood tables into an Engagement (no answer key, real data)."""
    tables = read_tables(acl_path)
    subledgers = {_SUBLEDGERS[name]: list(t.records) for name, t in tables.items()}
    if fye is None:
        years = [r["invoice_date"].year for r in subledgers.get("invoices", [])
                 if hasattr(r.get("invoice_date"), "year")]
        fye = f"{max(years)}-12-31" if years else "unknown"
    return Engagement(
        company="Rockwood", fye=fye, subledgers=subledgers,
        answer_key=[], reconstructed=False,
    )


def referential_integrity(tables: dict) -> dict:
    """Run every supported join; refuse any whose table or key field is absent."""
    run, refused, findings = [], [], []
    for j in JOINS:
        child, parent = tables.get(j.child), tables.get(j.parent)
        if child is None or parent is None:
            refused.append({"join": f"{j.child}.{j.child_key}->{j.parent}",
                            "reason": "child or parent table not readable"})
            continue
        if j.child_key in child.refused_fields or j.parent_key in parent.refused_fields:
            refused.append({"join": f"{j.child}.{j.child_key}->{j.parent}",
                            "reason": "key field is native-binary (refused by reader)"})
            continue
        parent_keys = {r[j.parent_key] for r in parent.records if r.get(j.parent_key)}
        v = orphan_verdicts(list(child.records), parent_keys, j)
        run.append({"join": f"{j.child}.{j.child_key}->{j.parent}",
                    "child_rows": len(child.records), "orphans": len(v)})
        findings.extend(v)
    return {"joins_run": run, "joins_refused": refused, "findings": findings,
            "orphan_total": len(findings)}


def ap_recovery(tables: dict, *, overbill_tol: float = 0.02) -> dict:
    """Run the AP-recovery checks Rockwood supports via noesis.ap; refuse the rest.

    * **Duplicate payments** — same vendor + voucher + amount paid more than once
      (`noesis.ap.duplicates`, invoice-keyed on the voucher number).
    * **Voucher overbill** — a voucher billed above its purchase order beyond
      ``overbill_tol`` (`noesis.ap.overbills`, using the Vouchers->Purchase_orders
      amount join).

    SPLIT is refused (Rockwood states no payment-structuring threshold; the
    Authorizations ``limit`` is per-employee approval authority, not a split
    policy), as are no-PO / no-receipt at the payment level.
    """
    payments = tables.get("Payments")
    vouchers = tables.get("Vouchers")
    pos = tables.get("Purchase_orders")
    ran, refused, findings = [], [], []

    if payments is not None:
        recs, params = _payment_records(list(payments.records))
        dup = duplicates(recs, canonical=True)
        findings += [_ap_verdict(f, params) for f in dup]
        ran.append({"check": "DUPLICATE (voucher-keyed)", "rows": len(recs),
                    "findings": len(dup)})
    else:
        refused.append({"check": "DUPLICATE", "reason": "Payments table not readable"})

    if vouchers is not None and pos is not None:
        recs, params = _voucher_po_records(list(vouchers.records), list(pos.records))
        ob = overbills(recs, tol=overbill_tol)
        params = {**params, "overbill_tol": overbill_tol}
        findings += [_ap_verdict(f, params) for f in ob]
        ran.append({"check": "OVERBILL (voucher vs PO)", "rows": len(recs),
                    "findings": len(ob)})
    else:
        refused.append({"check": "OVERBILL", "reason": "Vouchers or Purchase_orders not readable"})

    refused.append({"check": "SPLIT", "reason": "no payment-structuring threshold "
                    "in the corpus (Authorizations.limit is approval authority, not a split policy)"})
    refused.append({"check": "NO_PO / NO_RECEIPT", "reason": "no PO or goods-receipt field on payments"})

    return {"checks_ran": ran, "checks_refused": refused, "findings": findings,
            "recovered": round(sum(v.score for v in findings if v.score is not None), 2)}


def _payment_records(payments: list[dict]) -> tuple[list[Record], dict]:
    dated = [p for p in payments if hasattr(p.get("payment_date"), "toordinal")]
    origin = min((p["payment_date"] for p in dated), default=None)
    recs: list[Record] = []
    for i, p in enumerate(payments):
        amt, when = p.get("payment_amount"), p.get("payment_date")
        if not isinstance(amt, (int, float)) or amt <= 0:
            continue
        day = (when - origin).days if origin and hasattr(when, "toordinal") else 0
        recs.append(Record(id=i, vendor=p.get("vendor_number") or "",
                            invoice_no=p.get("voucher_number") or "",
                            amount=round(amt, 2), day=day))
    return recs, {"check": "duplicate_payment", "key": "vendor+voucher_number+amount"}


def _voucher_po_records(vouchers: list[dict], pos: list[dict]) -> tuple[list[Record], dict]:
    po_amt = {r["po_number"]: r.get("po_amount") for r in pos if r.get("po_number")}
    recs: list[Record] = []
    for i, v in enumerate(vouchers):
        amt = v.get("voucher_amount")
        pa = po_amt.get(v.get("po_number"))
        if not isinstance(amt, (int, float)) or not isinstance(pa, (int, float)):
            continue
        recs.append(Record(id=i, vendor=v.get("vendor_number") or "",
                            invoice_no=v.get("voucher_number") or "",
                            amount=round(amt, 2), day=0,
                            po_id=v.get("po_number"), po_amount=round(pa, 2)))
    return recs, {"check": "voucher_overbill", "key": "voucher_amount vs po_amount"}


def _ap_verdict(finding, params: dict) -> SeamVerdict:
    """Wrap a noesis.ap Finding as a canonical verdict carrying its parameters."""
    v = ap_to_verdict(finding)
    return SeamVerdict(
        domain="rockwood", key=v.key, verdict=v.verdict, policy=v.policy,
        sources=v.sources, score=v.score, reason=v.reason,
        evidence={**v.evidence, "parameters": params},
    )


def coverage_report(acl_path: str, *, overbill_tol: float = 0.02) -> dict:
    """The honest map: tables read, columns refused, procedures supported/refused."""
    tables = read_tables(acl_path)
    table_cov = {
        name: {"rows": len(t.records), "fields": len(t.layout.fields),
               "refused_fields": list(t.refused_fields)}
        for name, t in tables.items()
    }
    ri = referential_integrity(tables)
    ap = ap_recovery(tables, overbill_tol=overbill_tol)
    from noesis.audit.ranking import rank_research_queue
    from noesis.audit.structural import run_structural_audit
    structural = run_structural_audit(tables, amount_tolerance=overbill_tol)
    return {
        "company": "Rockwood",
        "tables_mapped": len(tables),
        "tables": table_cov,
        "supported_procedures": [
            "referential_integrity", "ap_recovery", "structural_coherence",
        ],
        "refused_procedures": _REFUSED_PROCEDURES,
        "referential_integrity": {
            "joins_run": ri["joins_run"], "joins_refused": ri["joins_refused"],
            "orphan_total": ri["orphan_total"],
        },
        "ap_recovery": {
            "checks_ran": ap["checks_ran"], "checks_refused": ap["checks_refused"],
            "recovered": ap["recovered"],
        },
        "structural_coherence": {
            "graph_stats": structural["graph_stats"],
            "routing": structural["routing"],
            "cycles": structural["cycles"],
            "refusals": structural["refusals"],
            "finding_count": len(structural["findings"]),
            "triage": structural["triage"].to_dict(),
            "fusion": structural["fusion"].to_dict(),
            "research_ranking": rank_research_queue(structural).to_dict(),
        },
        "findings": ri["findings"] + ap["findings"] + structural["findings"],
    }
