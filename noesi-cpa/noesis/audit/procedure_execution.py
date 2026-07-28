# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""Execute procedures newly supported by approved engagement evidence.

The evidence lifecycle establishes that a supplied file is suitable for use.  This
module performs the separate next act: parse it into a canonical role, verify the
actual contract fields, run the deterministic procedure, and seal a versioned run
record.  A received or approved file is never treated as a completed procedure.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

from noesis.audit.engagement_ingest import ingest_table
from noesis.audit.procedures import (
    PROCEDURES,
    apply_evidence_lifecycle,
    apply_selections,
    inventory_from_tables,
)
from noesis.audit.unified import classify_verdict
from noesis.seam.verdict import SeamVerdict


ENGINE_VERSION = "noesis-procedure-execution-v1"
_CONTRACTS = {contract.procedure_id: contract for contract in PROCEDURES}


def _records(tables: dict, role: str) -> list[dict]:
    table = tables.get(role)
    return list(getattr(table, "records", table) or ()) if table is not None else []


def _number(value) -> float | None:
    if isinstance(value, bool):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _tag(verdict: SeamVerdict) -> dict:
    return {
        "receipt_id": verdict.receipt_id,
        "tags": classify_verdict(verdict),
        "verdict": verdict.to_dict(),
    }


def _verdict(procedure_id: str, key: tuple, verdict: str, reason: str,
             evidence: dict, score: float | None = None) -> SeamVerdict:
    sources = (("approved_evidence",) if verdict == "ORPHAN"
               else ("approved_evidence", "procedure_contract"))
    return SeamVerdict(
        domain="audit_procedure_run", key=(procedure_id, *key), verdict=verdict,
        policy=f"{procedure_id}.v1", sources=sources,
        score=score, reason=reason, evidence=evidence,
    )


def _secure_evidence_path(root: Path, stored_path: str, expected_sha: str) -> Path:
    base = root.resolve()
    candidate = (base / stored_path).resolve()
    try:
        candidate.relative_to(base)
    except ValueError as exc:
        raise ValueError("evidence path escapes the engagement evidence store") from exc
    if not candidate.is_file():
        raise ValueError(f"stored evidence is missing: {stored_path}")
    actual = hashlib.sha256(candidate.read_bytes()).hexdigest()
    if actual != expected_sha:
        raise ValueError("stored evidence hash no longer matches its upload receipt")
    return candidate


def _approved_inputs(report: dict, engagement: dict, evidence_dir: str | Path
                     ) -> tuple[dict, dict, list[dict]]:
    tables = dict(report.get("_tables") or {})
    policies: dict[str, object] = {}
    inputs: list[dict] = []
    root = Path(evidence_dir)
    requests = {
        item["request_id"]: item
        for item in (report.get("procedure_coverage") or {}).get(
            "evidence_requests", [])
    }
    for request_id, record in engagement.get("evidence_requests", {}).items():
        request = requests.get(request_id)
        if not request or record.get("status") != "validated" \
                or record.get("review_status") != "approved":
            continue
        if request["kind"] == "policy":
            value = record.get("policy_value")
            if value not in (None, ""):
                policies[request["item"]] = value
            inputs.append({"request_id": request_id, "kind": "policy",
                           "item": request["item"], "value": value})
            continue
        role = request["item"] if request["kind"] == "dataset" \
            else request["item"].split(".", 1)[0]
        evidence = record.get("evidence", [])
        if not evidence:
            continue
        meta = evidence[-1]
        path = _secure_evidence_path(root, meta.get("stored_path", ""),
                                     meta.get("sha256", ""))
        table = ingest_table(role, str(path))
        tables[role] = table
        inputs.append({
            "request_id": request_id, "kind": request["kind"], "item": request["item"],
            "role": role, "sha256": meta["sha256"], "name": meta.get("name", ""),
            "rows": table.rows_in, "column_map": table.column_map,
            "refused_fields": list(table.refused_fields),
            "control_total": table.control_total,
        })
    return tables, policies, inputs


def _three_way_receipt(tables: dict) -> tuple[list[SeamVerdict], dict]:
    receipts = defaultdict(list)
    for row in _records(tables, "Goods_receipts"):
        receipts[str(row.get("po_number") or "")].append(row)
    findings = []
    vouchers = _records(tables, "Vouchers")
    for voucher in vouchers:
        vnum, po = str(voucher.get("voucher_number") or ""), str(voucher.get("po_number") or "")
        matched = receipts.get(po, [])
        billed = _number(voucher.get("voucher_amount"))
        received = sum(_number(row.get("received_amount")) or 0 for row in matched)
        if not matched:
            findings.append(_verdict(
                "ap.three_way_receipt_match", (vnum,), "ORPHAN",
                f"voucher {vnum} references PO {po} with no observed goods receipt",
                {"finding_class": "EXPECTED_BUT_MISSING", "cycle": "payables",
                 "voucher_number": vnum, "po_number": po,
                 "source_hash": voucher.get("source_hash"),
                 "limits": "absence may be timing, services, or an incomplete receiving export"},
                billed))
        elif billed is not None and received + max(0.01, 0.02 * abs(billed)) < billed:
            findings.append(_verdict(
                "ap.three_way_receipt_match", (vnum,), "CLASH",
                f"voucher {vnum} amount {billed} exceeds observed receipts {received}",
                {"finding_class": "PROVED_EXCEPTION", "cycle": "payables",
                 "voucher_number": vnum, "po_number": po, "voucher_amount": billed,
                 "received_amount": received,
                 "limits": "quantity, service, partial-delivery and unit-of-measure terms require review"},
                billed - received))
    return findings, {"population": len(vouchers), "exceptions": len(findings)}


def _balance_tie(tables: dict) -> tuple[list[SeamVerdict], dict]:
    rows = _records(tables, "AP_control_balance")
    findings = []
    for index, row in enumerate(rows, 1):
        subledger, gl = _number(row.get("subledger_balance")), _number(row.get("gl_balance"))
        if subledger is None or gl is None:
            continue
        difference = subledger - gl
        if abs(difference) > 0.01:
            findings.append(_verdict(
                "ap.subledger_gl_balance_tie", (str(row.get("period_end") or index),),
                "CLASH", f"AP subledger {subledger} does not tie to GL control {gl}",
                {"finding_class": "PROVED_EXCEPTION", "cycle": "financial_statements",
                 "subledger_balance": subledger, "gl_balance": gl,
                 "difference": difference, "source_hash": row.get("source_hash")},
                abs(difference)))
    return findings, {"population": len(rows), "exceptions": len(findings)}


def _split_payments(tables: dict, threshold) -> tuple[list[SeamVerdict], dict]:
    threshold = _number(threshold)
    if threshold is None or threshold <= 0:
        raise ValueError("split_threshold must be a positive number")
    groups = defaultdict(list)
    payments = _records(tables, "Payments")
    for row in payments:
        amount = _number(row.get("payment_amount"))
        if amount is not None and 0 < amount < threshold:
            groups[(str(row.get("vendor_number") or ""),
                    str(row.get("payment_date") or ""))].append(row)
    findings = []
    for (vendor, day), rows in groups.items():
        total = sum(_number(row.get("payment_amount")) or 0 for row in rows)
        if len(rows) > 1 and total >= threshold:
            ids = [str(row.get("payment_number") or "") for row in rows]
            findings.append(_verdict(
                "ap.split_payment_review", (vendor, day), "TENSION",
                f"{len(rows)} payments to vendor {vendor} on {day} total {total} around threshold {threshold}",
                {"finding_class": "STRUCTURAL_ANOMALY", "cycle": "payables",
                 "payment_numbers": ids, "total": total, "threshold": threshold,
                 "limits": "a cluster is a review lead; business purpose and approval evidence decide it"},
                total))
    return findings, {"population": len(payments), "exceptions": len(findings),
                      "threshold": threshold}


def execute_procedure(procedure_id: str, tables: dict, policies: dict | None = None
                      ) -> tuple[list[SeamVerdict], dict]:
    """Execute one registered incremental procedure over canonical tables."""
    policies = policies or {}
    if procedure_id in ("cash.bank_clearing", "gl.payment_posting"):
        from noesis.audit.closure import bank_gl_closure
        result = bank_gl_closure(tables)
        prefix = "closure.bank" if procedure_id == "cash.bank_clearing" else "closure.gl"
        findings = [item for item in result["findings"] if item.policy.startswith(prefix)]
        return findings, {**result["stats"], "exceptions": len(findings)}
    if procedure_id == "ap.three_way_receipt_match":
        return _three_way_receipt(tables)
    if procedure_id == "ap.subledger_gl_balance_tie":
        return _balance_tie(tables)
    if procedure_id == "ap.split_payment_review":
        return _split_payments(tables, policies.get("split_threshold"))
    if procedure_id == "forensic.closed_value_flow":
        from noesis.audit.structural import (
            build_rockwood_accounting_graph,
            directed_round_trip_findings,
        )
        findings, stats = directed_round_trip_findings(
            build_rockwood_accounting_graph(tables), 0.02)
        return findings, {"population": len(_records(tables, "Value_flows")),
                          "exceptions": len(findings), **stats}
    raise ValueError("no incremental executor is registered for this procedure")


def execute_ready_procedures(report: dict, engagement: dict,
                             evidence_dir: str | Path) -> dict:
    """Run every newly supported procedure and return latest run records by id."""
    coverage = apply_selections(
        report.get("procedure_coverage") or {"procedures": [], "evidence_requests": []},
        engagement.get("procedures", {}))
    coverage = apply_evidence_lifecycle(coverage, engagement.get("evidence_requests", {}))
    ready = [row for row in coverage.get("procedures", [])
             if row.get("selected", True) and row.get("execution_status") == "ready_to_run"]
    existing = dict(engagement.get("procedure_runs", {}))
    if not ready:
        return existing
    tables, policies, inputs = _approved_inputs(report, engagement, evidence_dir)
    inventory = inventory_from_tables(tables)
    for procedure in ready:
        pid = procedure["procedure_id"]
        contract = _CONTRACTS[pid]
        relevant_inputs = [item for item in inputs
                           if pid in next((request.get("unlocks", []) for request in
                                          coverage.get("evidence_requests", [])
                                          if request.get("request_id") == item["request_id"]), [])]
        fingerprint = {
            "engine": ENGINE_VERSION, "procedure_id": pid,
            "policy_version": contract.policy_version,
            "inputs": relevant_inputs, "policies": policies,
            "rerun_sequence": engagement.get("rerun_requests", {}).get(
                pid, {}).get("sequence", 0),
        }
        run_id = "run|" + hashlib.sha256(json.dumps(
            fingerprint, sort_keys=True, default=str,
            separators=(",", ":")).encode("utf-8")).hexdigest()
        if existing.get(pid, {}).get("run_id") == run_id:
            continue
        missing = {}
        for role, required in contract.required_fields.items():
            have = set(inventory.get(role, {}).get("fields", []))
            absent = [field for field in required if field not in have]
            if absent:
                missing[role] = absent
        try:
            if missing:
                raise ValueError(f"approved evidence does not map required fields: {missing}")
            findings, summary = execute_procedure(pid, tables, policies)
            status, error = "completed", ""
        except ValueError as exc:
            findings, summary, status, error = [], {"population": 0, "exceptions": 0}, "error", str(exc)
        previous_review = existing.get(pid, {})
        existing[pid] = {
            "run_id": run_id, "procedure_id": pid, "name": contract.name,
            "engine_version": ENGINE_VERSION, "policy_version": contract.policy_version,
            "executed_at": datetime.now(timezone.utc).isoformat(),
            "status": status, "error": error, "inputs": relevant_inputs,
            "summary": summary, "findings": [_tag(item) for item in findings],
            "prepared_by": "noesis deterministic executor",
            "supersedes_run_id": previous_review.get("run_id", ""),
            "rerun_request": engagement.get("rerun_requests", {}).get(pid, {}),
        }
    return existing


def merge_run_findings(report: dict, engagement: dict) -> dict:
    """Return a shallow report copy with completed incremental findings included."""
    merged = {**report, "verdicts": list(report.get("verdicts", []))}
    seen = {item.get("receipt_id") for item in merged["verdicts"]}
    for run in engagement.get("procedure_runs", {}).values():
        if run.get("status") != "completed":
            continue
        for item in run.get("findings", []):
            if item.get("receipt_id") not in seen:
                merged["verdicts"].append(item)
                seen.add(item.get("receipt_id"))
    return merged
