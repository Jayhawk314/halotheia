# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""Versioned audit-procedure contracts and engagement coverage compilation.

The detector engines answer findings.  Procedure contracts answer the question
that must come first: given the supplied roles, fields, and approved policies,
which procedures are executable, partial, blocked, or intentionally not selected?
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
import hashlib
import json


SCHEMA_VERSION = "noesis-procedure-coverage-v1"


@dataclass(frozen=True)
class ProcedureContract:
    procedure_id: str
    name: str
    objective: str
    cycle: str
    assertions: tuple[str, ...]
    required_fields: dict[str, tuple[str, ...]]
    required_policies: tuple[str, ...] = ()
    evidence_source: str = "client accounting export"
    policy_version: str = "v1"
    denominator_role: str = "Payments"
    default_selected: bool = True
    limitations: str = ""

    def to_dict(self) -> dict:
        value = asdict(self)
        value["assertions"] = list(self.assertions)
        value["required_fields"] = {
            role: list(fields) for role, fields in self.required_fields.items()
        }
        value["required_policies"] = list(self.required_policies)
        return value


PROCEDURES: tuple[ProcedureContract, ...] = (
    ProcedureContract(
        "ap.payment_voucher_reference", "Payment-to-voucher reference",
        "Determine whether every recorded payment references an observed voucher.",
        "payables", ("occurrence", "accuracy"),
        {"Payments": ("payment_number", "voucher_number"),
         "Vouchers": ("voucher_number",)},
    ),
    ProcedureContract(
        "ap.voucher_po_reference", "Voucher-to-purchase-order reference",
        "Determine whether every voucher expected to have a PO references an observed PO.",
        "payables", ("occurrence", "authorization"),
        {"Vouchers": ("voucher_number", "po_number"),
         "Purchase_orders": ("po_number",)}, denominator_role="Vouchers",
    ),
    ProcedureContract(
        "ap.document_chain", "PO → voucher → payment chain coherence",
        "Test whether the supplied AP document chain closes and amounts/dates cohere.",
        "payables", ("occurrence", "accuracy", "cutoff"),
        {"Purchase_orders": ("po_number", "vendor_number", "po_amount", "po_date"),
         "Vouchers": ("voucher_number", "po_number", "vendor_number",
                      "voucher_amount", "voucher_date"),
         "Payments": ("payment_number", "voucher_number", "vendor_number",
                      "payment_amount", "payment_date")},
        limitations="Document-chain coherence does not authenticate any document.",
    ),
    ProcedureContract(
        "ap.segregation_of_duties", "Payment segregation of duties",
        "Evaluate observed separation between payment creation and approval.",
        "payables", ("authorization",),
        {"Payments": ("payment_number", "created_by", "approved_by")},
        evidence_source="payment workflow or approval log",
        limitations="Field semantics and compensating controls require auditor evaluation.",
    ),
    ProcedureContract(
        "ap.vendor_relational_twins", "Vendor relational-twin screening",
        "Identify vendors with unusually similar observed identities or relationships.",
        "payables", ("occurrence",),
        {"Vendors": ("vendor_number", "vendor_name")}, denominator_role="Vendors",
        limitations="A structural twin is an investigation lead, not proof of duplication or fraud.",
    ),
    ProcedureContract(
        "cash.bank_clearing", "Payment-to-bank clearing",
        "Determine whether recorded payments clear through independent bank evidence.",
        "cash", ("occurrence", "completeness", "accuracy"),
        {"Payments": ("payment_number", "payment_amount", "payment_date"),
         "Bank": ("bank_txn_id", "payment_number", "amount", "bank_date")},
        evidence_source="independent bank or cash-disbursements feed",
    ),
    ProcedureContract(
        "gl.payment_posting", "Payment-to-general-ledger posting",
        "Determine whether payments post to the GL at the expected amount and period.",
        "financial_statements", ("completeness", "accuracy", "cutoff"),
        {"Payments": ("payment_number", "voucher_number", "payment_amount", "payment_date"),
         "GL": ("gl_entry_id", "reference", "amount", "gl_date")},
        evidence_source="general ledger export",
    ),
    ProcedureContract(
        "ap.subledger_gl_balance_tie", "AP subledger-to-GL control-account tie",
        "Reconcile the period-end AP subledger balance to the GL control account.",
        "financial_statements", ("completeness", "accuracy"),
        {"AP_control_balance": ("period_end", "subledger_balance", "gl_balance")},
        evidence_source="period-end AP reconciliation and GL control balance",
    ),
    ProcedureContract(
        "ap.three_way_receipt_match", "PO/invoice/goods-receipt three-way match",
        "Determine whether invoiced and paid goods were ordered and received.",
        "payables", ("occurrence", "accuracy", "authorization"),
        {"Purchase_orders": ("po_number", "po_amount"),
         "Vouchers": ("voucher_number", "po_number", "voucher_amount"),
         "Goods_receipts": ("receipt_number", "po_number", "received_amount")},
        evidence_source="PO, invoice, and receiving records",
    ),
    ProcedureContract(
        "ap.split_payment_review", "Split-payment review",
        "Identify payments clustered below an approved authorization threshold.",
        "payables", ("authorization",),
        {"Payments": ("payment_number", "vendor_number", "payment_amount", "payment_date")},
        required_policies=("split_threshold",),
        limitations="A cluster is advisory and requires business-purpose review.",
    ),
    ProcedureContract(
        "forensic.closed_value_flow", "Closed-population value-flow review",
        "Screen complete directed value flows for coherent round trips.",
        "forensic", ("occurrence",),
        {"Value_flows": ("source_entity", "target_entity", "amount", "flow_date")},
        evidence_source="complete counterparty-to-company inflow and outflow feed",
        denominator_role="Value_flows",
        limitations="A coherent cycle is a lead, not an allegation of fraud.",
    ),
)


def inventory_from_tables(tables: dict) -> dict:
    """Build a canonical role/field inventory from ingested or ACL table objects."""
    inventory: dict[str, dict] = {}
    for role, table in tables.items():
        records = list(getattr(table, "records", table if isinstance(table, list) else []))
        mapping = getattr(table, "column_map", {}) or {}
        fields = set(mapping)
        for record in records[:100]:
            if isinstance(record, dict):
                fields.update(k for k in record if not str(k).startswith("source_"))
        inventory[role] = {
            "fields": sorted(fields),
            "rows": len(records),
            "control_total": getattr(table, "control_total", None),
            "source_file": getattr(table, "source_file", ""),
        }
    return inventory


def _request_id(kind: str, value: str) -> str:
    raw = f"{kind}|{value}".encode("utf-8")
    return "request|" + hashlib.sha256(raw).hexdigest()[:20]


def compile_coverage(inventory: dict, *, policies: dict | None = None,
                     contracts: tuple[ProcedureContract, ...] = PROCEDURES) -> dict:
    """Compile one engagement inventory against the versioned contracts."""
    policies = policies or {}
    rows = []
    for contract in contracts:
        missing_roles = [role for role in contract.required_fields if role not in inventory]
        missing_fields: dict[str, list[str]] = {}
        for role, required in contract.required_fields.items():
            if role in missing_roles:
                continue
            have = set(inventory.get(role, {}).get("fields", []))
            absent = [field for field in required if field not in have]
            if absent:
                missing_fields[role] = absent
        missing_policies = [name for name in contract.required_policies
                            if policies.get(name) in (None, "")]
        if missing_roles:
            status = "blocked"
        elif missing_fields or missing_policies:
            status = "partial"
        else:
            status = "executable"
        row = contract.to_dict()
        row.update({
            "status": status,
            "selected": contract.default_selected,
            "missing_roles": missing_roles,
            "missing_fields": missing_fields,
            "missing_policies": missing_policies,
            "population": inventory.get(contract.denominator_role, {}).get("rows"),
            "execution_status": "completed" if status == "executable" else "not_run",
        })
        rows.append(row)
    return {
        "schema_version": SCHEMA_VERSION,
        "inventory": inventory,
        "procedures": rows,
        "summary": _summary(rows),
        "evidence_requests": evidence_requests(rows),
    }


def apply_selections(coverage: dict, selections: dict) -> dict:
    """Overlay auditor selection/rationale without mutating compiled coverage."""
    result = json.loads(json.dumps(coverage))
    for row in result.get("procedures", []):
        decision = selections.get(row["procedure_id"], {})
        row["selected"] = bool(decision.get("selected", row.get("selected", True)))
        row["selection_rationale"] = str(decision.get("rationale", ""))
        row["effective_status"] = row["status"] if row["selected"] else "not_selected"
    result["summary"] = _summary(result.get("procedures", []), effective=True)
    result["evidence_requests"] = evidence_requests(result.get("procedures", []))
    return result


def apply_evidence_lifecycle(coverage: dict, records: dict) -> dict:
    """Overlay request state and compile reviewed evidence into procedure support.

    Evidence changes coverage only after a preparer validates it and a different
    reviewer approves that validation.  A procedure newly supported this way is
    ``ready_to_run`` rather than completed: receiving a file is not execution.
    """
    result = json.loads(json.dumps(coverage))
    requests = result.get("evidence_requests", [])
    fulfilled: dict[str, dict] = {}
    for request in requests:
        current = records.get(request["request_id"], {})
        request["current"] = current
        request["status"] = current.get("status", "open")
        request["review_status"] = current.get("review_status", "not_reviewed")
        request["evidence"] = current.get("evidence", [])
        request["fulfilled"] = (
            request["status"] == "validated"
            and request["review_status"] == "approved"
        )
        if request["fulfilled"]:
            fulfilled[request["request_id"]] = request

    for procedure in result.get("procedures", []):
        original_status = procedure.get("status", "blocked")
        support = [request for request in fulfilled.values()
                   if procedure.get("procedure_id") in request.get("unlocks", [])]
        for request in support:
            if request["kind"] == "dataset":
                procedure["missing_roles"] = [
                    role for role in procedure.get("missing_roles", [])
                    if role != request["item"]
                ]
            elif request["kind"] == "field" and "." in request["item"]:
                role, field = request["item"].split(".", 1)
                fields = [name for name in procedure.get("missing_fields", {}).get(role, [])
                          if name != field]
                if fields:
                    procedure.setdefault("missing_fields", {})[role] = fields
                else:
                    procedure.get("missing_fields", {}).pop(role, None)
            elif request["kind"] == "policy":
                procedure["missing_policies"] = [
                    policy for policy in procedure.get("missing_policies", [])
                    if policy != request["item"]
                ]
        if procedure.get("missing_roles"):
            status = "blocked"
        elif procedure.get("missing_fields") or procedure.get("missing_policies"):
            status = "partial"
        else:
            status = "executable"
        procedure["status"] = status
        procedure["effective_status"] = (
            status if procedure.get("selected", True) else "not_selected"
        )
        procedure["supporting_evidence"] = [
            {"request_id": request["request_id"], "item": request["item"],
             "evidence": request.get("evidence", [])}
            for request in support
        ]
        if original_status != "executable" and status == "executable":
            procedure["execution_status"] = "ready_to_run"

    result["summary"] = _summary(result.get("procedures", []), effective=True)
    result["request_summary"] = {
        status: sum(1 for request in requests if request.get("status") == status)
        for status in ("open", "requested", "received", "validated",
                       "rejected", "superseded")
    }
    result["open_evidence_requests"] = [
        request for request in requests if not request.get("fulfilled")
        and request.get("status") != "superseded"
    ]
    return result


def apply_run_results(coverage: dict, runs: dict) -> dict:
    """Overlay immutable executor results and human review onto coverage rows."""
    result = json.loads(json.dumps(coverage))
    for procedure in result.get("procedures", []):
        run = runs.get(procedure.get("procedure_id"))
        if not run or procedure.get("status") != "executable":
            continue
        procedure["procedure_run"] = run
        procedure["execution_status"] = (
            "completed" if run.get("status") == "completed" else "error"
        )
    return result


def _summary(rows: list[dict], effective: bool = False) -> dict:
    counts = {name: 0 for name in ("executable", "partial", "blocked", "not_selected")}
    for row in rows:
        status = row.get("effective_status") if effective else row.get("status")
        counts[status] = counts.get(status, 0) + 1
    return {**counts, "total": len(rows)}


def evidence_requests(rows: list[dict]) -> list[dict]:
    """Group missing roles/fields/policies into requests tied to procedures."""
    grouped: dict[tuple[str, str], dict] = {}
    for row in rows:
        if not row.get("selected", True):
            continue
        for role in row.get("missing_roles", []):
            key = ("role", role)
            request = grouped.setdefault(key, {
                "request_id": _request_id(*key), "kind": "dataset",
                "item": role, "owner": "client data owner", "unlocks": [],
                "cycles": set(), "assertions": set(),
            })
            request["unlocks"].append(row["procedure_id"])
            request["cycles"].add(row["cycle"])
            request["assertions"].update(row["assertions"])
        for role, fields in row.get("missing_fields", {}).items():
            for field in fields:
                key = ("field", f"{role}.{field}")
                request = grouped.setdefault(key, {
                    "request_id": _request_id(*key), "kind": "field",
                    "item": f"{role}.{field}", "owner": "client data owner",
                    "unlocks": [], "cycles": set(), "assertions": set(),
                })
                request["unlocks"].append(row["procedure_id"])
                request["cycles"].add(row["cycle"])
                request["assertions"].update(row["assertions"])
        for policy in row.get("missing_policies", []):
            key = ("policy", policy)
            request = grouped.setdefault(key, {
                "request_id": _request_id(*key), "kind": "policy",
                "item": policy, "owner": "engagement team", "unlocks": [],
                "cycles": set(), "assertions": set(),
            })
            request["unlocks"].append(row["procedure_id"])
            request["cycles"].add(row["cycle"])
            request["assertions"].update(row["assertions"])
    out = []
    for request in grouped.values():
        request["unlocks"] = sorted(set(request["unlocks"]))
        request["cycles"] = sorted(request["cycles"])
        request["assertions"] = sorted(request["assertions"])
        out.append(request)
    return sorted(out, key=lambda item: (item["kind"], item["item"]))
