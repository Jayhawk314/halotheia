# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""engagement_ingest — ingest a client's own multi-file AP engagement.

The Rockwood path reads one bundled ACL corpus. Real clients export *separate*
CSVs — a vendor master, purchase orders, invoices/vouchers, payments — with their
own column names. This adapter maps each file's columns to the canonical AP roles
the structural engine already consumes, so triage / fusion / referential / recovery
run on a client's books, not only on Rockwood.

It is honest about what it received: every file gets a SHA-256 digest and a control
total, every row keeps its source line number and a row hash, unmapped columns and
absent required keys are recorded as refusals rather than guessed, and procedures
whose tables/keys are missing are refused rather than faked. The output ``tables``
dict is the same shape ``run_structural_audit`` / ``referential_integrity`` /
``ap_recovery`` read from Rockwood.

    python -m noesis.audit.engagement_ingest --company Acme --fye 2023-12-31 \
        --vendors vendors.csv --purchase-orders po.csv \
        --vouchers invoices.csv --payments payments.csv
"""

from __future__ import annotations

import argparse
import csv
from dataclasses import dataclass, field
import hashlib
import json
from pathlib import Path

from noesis.audit.gl import _num, _parse_date
from noesis.audit.structural import content_hash


# Canonical table -> (field -> header synonyms). Field order is the detection
# priority; keys are listed before names so an ambiguous "vendor" header binds the
# id first. Canonical field names match exactly what the engine reads.
ROLE_SCHEMAS: dict[str, dict[str, list[str]]] = {
    "Vendors": {
        "vendor_number": ["vendor number", "vendor no", "vendor id", "vendor code",
                          "supplier number", "supplier no", "supplier id", "vendor"],
        "vendor_name": ["vendor name", "supplier name", "payee name", "name"],
    },
    "Employees": {
        "employee_number": ["employee number", "employee no", "employee id",
                            "emp id", "emp no", "staff id", "employee"],
        "employee_name": ["employee name", "name"],
    },
    "Purchase_orders": {
        "po_number": ["po number", "po no", "po id", "purchase order number",
                     "purchase order no", "purchase order", "po"],
        "vendor_number": ["vendor number", "vendor no", "vendor id", "supplier number",
                         "supplier id", "vendor"],
        "po_amount": ["po amount", "purchase order amount", "po total", "amount", "total"],
        "po_date": ["po date", "purchase order date", "order date", "date"],
        "created_by": ["created by", "entered by", "requested by", "buyer"],
        "approved_by": ["approved by", "authorized by", "approver"],
        "created_on": ["created on", "created date", "entry date"],
        "approved_on": ["approved on", "approved date", "approval date"],
    },
    "Vouchers": {
        "voucher_number": ["voucher number", "voucher no", "voucher id",
                          "invoice number", "invoice no", "invoice id", "voucher", "invoice"],
        "po_number": ["po number", "po no", "purchase order number", "purchase order", "po"],
        "vendor_number": ["vendor number", "vendor no", "vendor id", "supplier number",
                         "supplier id", "vendor"],
        "voucher_amount": ["voucher amount", "invoice amount", "invoice total",
                          "amount", "total"],
        "voucher_date": ["voucher date", "invoice date", "date"],
        "created_by": ["created by", "entered by"],
        "approved_by": ["approved by", "authorized by", "approver"],
    },
    "Payments": {
        "payment_number": ["payment number", "payment no", "payment id",
                          "disbursement number", "check number", "check no",
                          "cheque number", "payment"],
        "voucher_number": ["voucher number", "voucher no", "invoice number",
                          "invoice no", "voucher", "invoice"],
        "vendor_number": ["vendor number", "vendor no", "vendor id", "supplier number",
                         "supplier id", "vendor"],
        "payment_amount": ["payment amount", "paid amount", "check amount",
                          "disbursement amount", "amount", "total"],
        "payment_date": ["payment date", "check date", "paid date", "date"],
        "created_by": ["created by", "entered by"],
        "approved_by": ["approved by", "authorized by", "approver"],
        "check_number": ["check number", "check no", "cheque number"],
    },
    "Value_flows": {
        "flow_id": ["flow id", "flow", "transfer id", "transaction id", "id"],
        "source_entity": ["source entity", "source", "from", "from entity", "payer"],
        "target_entity": ["target entity", "target", "to", "to entity", "payee"],
        "amount": ["amount", "value", "total"],
        "flow_date": ["flow date", "date", "value date"],
        "relation": ["relation", "type"],
        "flow_type": ["flow type", "type", "category"],
    },
    "Bank": {
        "bank_txn_id": ["bank txn id", "bank transaction id", "transaction id",
                       "txn id", "bank id", "id"],
        "payment_number": ["payment number", "payment no", "check number", "check no",
                          "cheque number", "reference", "payment"],
        "amount": ["amount", "debit", "disbursement amount", "check amount", "value"],
        "bank_date": ["bank date", "cleared date", "value date", "posting date", "date"],
    },
    "GL": {
        "gl_entry_id": ["gl entry id", "gl id", "entry id", "journal id",
                       "je id", "line id", "id"],
        "account": ["account", "gl account", "account number", "account no", "acct"],
        "reference": ["reference", "ref", "document", "document number", "source document",
                     "payment number", "voucher number", "invoice number"],
        "amount": ["amount", "debit", "credit", "value"],
        "gl_date": ["gl date", "posting date", "post date", "effective date", "date"],
    },
    "Goods_receipts": {
        "receipt_number": ["receipt number", "receipt no", "goods receipt number",
                           "goods receipt no", "grn", "receipt id", "id"],
        "po_number": ["po number", "po no", "purchase order number",
                      "purchase order", "po"],
        "received_amount": ["received amount", "receipt amount", "goods received value",
                            "amount", "value", "total"],
        "receipt_date": ["receipt date", "goods received date", "received date", "date"],
    },
    "AP_control_balance": {
        "period_end": ["period end", "period end date", "balance date", "date"],
        "subledger_balance": ["subledger balance", "ap subledger balance",
                              "payables subledger", "subledger"],
        "gl_balance": ["gl balance", "control account balance", "ap control balance",
                       "general ledger balance"],
    },
}

# Fields to coerce to float / to date during normalization.
_AMOUNT_FIELDS = {"po_amount", "voucher_amount", "payment_amount", "amount",
                  "received_amount", "subledger_balance", "gl_balance"}
_DATE_FIELDS = {"po_date", "voucher_date", "payment_date", "flow_date",
                "created_on", "approved_on", "bank_date", "gl_date",
                "receipt_date", "period_end"}
# Keys that must be present for the table to be joinable/usable.
_REQUIRED: dict[str, tuple[str, ...]] = {
    "Vendors": ("vendor_number",),
    "Employees": ("employee_number",),
    "Purchase_orders": ("po_number", "vendor_number"),
    "Vouchers": ("voucher_number",),
    "Payments": ("payment_number",),
    "Value_flows": ("source_entity", "target_entity"),
    "Bank": ("bank_txn_id", "payment_number"),
    "GL": ("gl_entry_id", "reference"),
    "Goods_receipts": ("receipt_number", "po_number"),
    "AP_control_balance": ("period_end", "subledger_balance", "gl_balance"),
}


def _norm(header: str) -> str:
    return "".join(ch for ch in (header or "").lower() if ch.isalnum())


def detect_columns(headers: list[str], schema: dict[str, list[str]]) -> dict[str, str]:
    """Map canonical fields to actual headers (alphanumeric-normalized, no reuse)."""
    norm_syn = {f: {_norm(s) for s in syns} for f, syns in schema.items()}
    mapping: dict[str, str] = {}
    used: set[str] = set()
    for field_name in schema:  # detection priority = declaration order
        for header in headers:
            if header in used:
                continue
            if _norm(header) in norm_syn[field_name]:
                mapping[field_name] = header
                used.add(header)
                break
    return mapping


@dataclass
class IngestedTable:
    """One ingested file mapped to a canonical role, with lineage."""

    name: str
    records: list[dict] = field(default_factory=list)
    refused_fields: tuple[str, ...] = ()
    source_file: str = ""
    sha256: str = ""
    rows_in: int = 0
    column_map: dict[str, str] = field(default_factory=dict)
    unmapped_headers: tuple[str, ...] = ()
    control_total: float | None = None

    def lineage(self) -> dict:
        return {
            "table": self.name,
            "source_file": self.source_file,
            "sha256": self.sha256,
            "rows_in": self.rows_in,
            "rows_loaded": len(self.records),
            "column_map": self.column_map,
            "unmapped_headers": list(self.unmapped_headers),
            "refused_fields": list(self.refused_fields),
            "control_total": self.control_total,
        }


@dataclass
class IngestedEngagement:
    company: str
    fye: str
    tables: dict[str, IngestedTable] = field(default_factory=dict)

    def manifest(self) -> dict:
        return {
            "company": self.company,
            "fye": self.fye,
            "files": [t.lineage() for t in self.tables.values()],
        }


def _read_csv(path: str) -> tuple[list[dict], list[str], str]:
    raw = Path(path).read_bytes()
    sha = hashlib.sha256(raw).hexdigest()
    text = raw.decode("utf-8-sig", errors="replace")
    rows = list(csv.DictReader(text.splitlines()))
    headers = list(rows[0].keys()) if rows else []
    return rows, headers, sha


def ingest_table(name: str, path: str) -> IngestedTable:
    """Read one client CSV into a canonical role table with lineage + refusals."""
    schema = ROLE_SCHEMAS[name]
    rows, headers, sha = _read_csv(path)
    column_map = detect_columns(headers, schema)
    mapped_headers = set(column_map.values())
    amount_field = next((f for f in schema if f in _AMOUNT_FIELDS), None)

    records: list[dict] = []
    control_total = 0.0
    have_amount = amount_field in column_map if amount_field else False
    for source_row, raw in enumerate(rows, 2):
        record: dict = {}
        for field_name, header in column_map.items():
            value = raw.get(header)
            if field_name in _AMOUNT_FIELDS:
                record[field_name] = _num(value)
            elif field_name in _DATE_FIELDS:
                record[field_name] = _parse_date(value)
            else:
                record[field_name] = (value or "").strip()
        record["source_row"] = source_row
        record["source_hash"] = content_hash(raw)
        records.append(record)
        if have_amount and record.get(amount_field) is not None:
            control_total += record[amount_field]

    refused = tuple(f for f in schema if f not in column_map)
    unmapped = tuple(h for h in headers if h not in mapped_headers)
    return IngestedTable(
        name=name,
        records=records,
        refused_fields=refused,
        source_file=path.replace("\\", "/").rsplit("/", 1)[-1],
        sha256=sha,
        rows_in=len(rows),
        column_map=column_map,
        unmapped_headers=unmapped,
        control_total=round(control_total, 2) if have_amount else None,
    )


def ingest_engagement(
    files: dict[str, str], company: str = "client", fye: str = ""
) -> IngestedEngagement:
    """Ingest a role->path map into a canonical, engine-ready engagement."""
    tables: dict[str, IngestedTable] = {}
    for name, path in files.items():
        if name not in ROLE_SCHEMAS:
            raise ValueError(f"unknown role {name!r}; expected one of {list(ROLE_SCHEMAS)}")
        tables[name] = ingest_table(name, path)
    return IngestedEngagement(company=company, fye=fye, tables=tables)


def ingestion_role_coverage(engagement: IngestedEngagement) -> dict:
    """Describe usable/missing input roles without running detector engines.

    The stage UI uses this before the unified audit so client-file coverage is
    carried into Scope without paying for a second structural-engine run.
    """
    supported: list[str] = []
    refused: list[dict] = []
    for role in ("Vendors", "Purchase_orders", "Vouchers", "Payments"):
        table = engagement.tables.get(role)
        if table is None:
            refused.append({"table": role, "cycle": "payables",
                            "reason": "no file provided for this role"})
            continue
        missing = [field for field in _REQUIRED.get(role, ())
                   if field in table.refused_fields]
        if missing:
            refused.append({
                "table": role,
                "cycle": "payables",
                "reason": f"required keys unmapped: {missing}",
            })
        else:
            supported.append(role)
    for role in ("Employees", "Value_flows", "Bank", "GL", "Goods_receipts",
                 "AP_control_balance"):
        table = engagement.tables.get(role)
        if table is None:
            continue
        missing = [field for field in _REQUIRED.get(role, ())
                   if field in table.refused_fields]
        if missing:
            refused.append({
                "table": role,
                "cycle": "payables" if role == "Employees" else "unassigned",
                "reason": f"required keys unmapped: {missing}",
            })
        else:
            supported.append(role)
    return {"supported_roles": supported, "refused": refused}


def engagement_coverage_report(engagement: IngestedEngagement) -> dict:
    """Run the AP + structural engine over an ingested client engagement."""
    from noesis.audit.rockwood import ap_recovery, referential_integrity
    from noesis.audit.structural import run_structural_audit

    tables = engagement.tables
    ri = referential_integrity(tables)
    ap = ap_recovery(tables)
    structural = run_structural_audit(tables)

    role_coverage = ingestion_role_coverage(engagement)
    # Bank/GL closure runs inside run_structural_audit; its refusals (incl. GL and
    # bank when absent) come through structural["refusals"] below — no manual refusal.

    findings = ri["findings"] + ap["findings"] + structural["findings"]
    return {
        "company": engagement.company,
        "fye": engagement.fye,
        "manifest": engagement.manifest(),
        "tables_ingested": {name: t.lineage() for name, t in tables.items()},
        "supported_roles": role_coverage["supported_roles"],
        "refused": (role_coverage["refused"] + ri.get("refused", [])
                    + ap.get("checks_refused", [])
                    + structural["refusals"]),
        "referential_integrity": {"findings": len(ri["findings"])},
        "ap_recovery": {"recovered": ap["recovered"], "findings": len(ap["findings"])},
        "structural_coherence": {
            "graph_stats": structural["graph_stats"],
            "routing": structural["routing"],
            "triage": structural["triage"].to_dict(),
            "fusion": structural["fusion"].to_dict(),
            "closure": structural["closure"],
            "refusals": structural["refusals"],
            "finding_count": len(structural["findings"]),
        },
        "findings": findings,
        "finding_count": len(findings),
    }


_CLI_ROLES = {
    "vendors": "Vendors", "employees": "Employees",
    "purchase_orders": "Purchase_orders", "vouchers": "Vouchers",
    "payments": "Payments", "value_flows": "Value_flows",
    "bank": "Bank", "gl": "GL",
    "goods_receipts": "Goods_receipts",
    "ap_control_balance": "AP_control_balance",
}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        prog="python -m noesis.audit.engagement_ingest", description=__doc__
    )
    ap.add_argument("--company", default="client")
    ap.add_argument("--fye", default="")
    for flag in _CLI_ROLES:
        ap.add_argument(f"--{flag.replace('_', '-')}", metavar="CSV",
                        help=f"{flag} CSV file")
    ap.add_argument("--out", help="write the full coverage report as JSON")
    args = ap.parse_args(argv)

    files = {
        role: getattr(args, flag)
        for flag, role in _CLI_ROLES.items() if getattr(args, flag)
    }
    if not files:
        ap.error("provide at least one role file (e.g. --payments payments.csv)")

    engagement = ingest_engagement(files, company=args.company, fye=args.fye)
    report = engagement_coverage_report(engagement)

    print(f"engagement: {report['company']}  (FYE {report['fye'] or 'n/a'})")  # noqa: T201
    for lin in report["manifest"]["files"]:
        ct = "" if lin["control_total"] is None else f"  control_total={lin['control_total']:,.2f}"
        print(f"  {lin['table']:<16} {lin['rows_loaded']:>6} rows  "  # noqa: T201
              f"sha256={lin['sha256'][:12]}{ct}")
        if lin["refused_fields"]:
            print(f"      unmapped canonical fields: {lin['refused_fields']}")  # noqa: T201
    print("supported roles:", ", ".join(report["supported_roles"]) or "none")  # noqa: T201
    for r in report["refused"][:12]:
        label = r.get("table") or r.get("procedure") or r.get("check") or r.get("join")
        print(f"  REFUSED {label}: {r['reason']}")  # noqa: T201
    tri = report["structural_coherence"]["triage"]["stats"]
    print(f"triage: {tri['cleared']} cleared / {tri['research']} research "  # noqa: T201
          f"of {tri['population']} disbursements")
    fus = report["structural_coherence"]["fusion"]["stats"]
    print(f"fusion: {fus['entities_fused']} entities fused "  # noqa: T201
          f"({fus['ambiguous']} ambiguous)")
    print(f"findings: {report['finding_count']} sealed receipts")  # noqa: T201
    if args.out:
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out).write_text(json.dumps(report, indent=2, default=str),
                                  encoding="utf-8")
        print(f"wrote {args.out}")  # noqa: T201
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
