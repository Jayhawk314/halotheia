# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""Procedure contracts compile supplied evidence into honest coverage."""

from noesis.audit.procedures import (
    apply_evidence_lifecycle,
    apply_selections,
    compile_coverage,
)


def _inventory():
    return {
        "Vendors": {"fields": ["vendor_number", "vendor_name"], "rows": 3},
        "Purchase_orders": {
            "fields": ["po_number", "vendor_number", "po_amount", "po_date"],
            "rows": 5,
        },
        "Vouchers": {
            "fields": ["voucher_number", "po_number", "vendor_number",
                       "voucher_amount", "voucher_date"],
            "rows": 5,
        },
        "Payments": {
            "fields": ["payment_number", "voucher_number", "vendor_number",
                       "payment_amount", "payment_date", "created_by", "approved_by"],
            "rows": 5,
        },
    }


def test_coverage_separates_executable_partial_and_blocked():
    result = compile_coverage(_inventory())
    by_id = {row["procedure_id"]: row for row in result["procedures"]}
    assert by_id["ap.document_chain"]["status"] == "executable"
    assert by_id["ap.document_chain"]["population"] == 5
    assert by_id["ap.split_payment_review"]["status"] == "partial"
    assert by_id["ap.split_payment_review"]["missing_policies"] == ["split_threshold"]
    assert by_id["cash.bank_clearing"]["status"] == "blocked"
    assert by_id["cash.bank_clearing"]["missing_roles"] == ["Bank"]
    requests = {item["item"]: item for item in result["evidence_requests"]}
    assert "Bank" in requests
    assert "cash.bank_clearing" in requests["Bank"]["unlocks"]
    assert "split_threshold" in requests


def test_selection_overlay_removes_requests_but_requires_a_rationale_upstream():
    compiled = compile_coverage(_inventory())
    selected = apply_selections(compiled, {
        "cash.bank_clearing": {
            "selected": False, "rationale": "separate bank-reconciliation engagement",
        },
    })
    bank = next(row for row in selected["procedures"]
                if row["procedure_id"] == "cash.bank_clearing")
    assert bank["effective_status"] == "not_selected"
    assert selected["summary"]["not_selected"] == 1
    assert not any("cash.bank_clearing" in request["unlocks"]
                   for request in selected["evidence_requests"])


def test_only_independently_approved_evidence_changes_procedure_support():
    selected = apply_selections(compile_coverage(_inventory()), {})
    bank_request = next(item for item in selected["evidence_requests"]
                        if item["item"] == "Bank")
    evidence = {
        "name": "bank.csv", "size": 42, "sha256": "a" * 64,
        "media_type": "text/csv", "stored_path": "state/evidence/bank.csv",
    }
    received = apply_evidence_lifecycle(selected, {
        bank_request["request_id"]: {
            "status": "received", "review_status": "not_reviewed",
            "evidence": [evidence],
        },
    })
    bank = next(item for item in received["procedures"]
                if item["procedure_id"] == "cash.bank_clearing")
    assert bank["status"] == "blocked"

    approved = apply_evidence_lifecycle(selected, {
        bank_request["request_id"]: {
            "status": "validated", "review_status": "approved",
            "prepared_by": "Auditor A", "reviewed_by": "Auditor B",
            "validation_note": "period and required fields inspected",
            "evidence": [evidence],
        },
    })
    bank = next(item for item in approved["procedures"]
                if item["procedure_id"] == "cash.bank_clearing")
    assert bank["status"] == "executable"
    assert bank["execution_status"] == "ready_to_run"
    assert bank["supporting_evidence"][0]["request_id"] == bank_request["request_id"]
    assert approved["request_summary"]["validated"] == 1
    assert bank_request["request_id"] not in {
        item["request_id"] for item in approved["open_evidence_requests"]
    }


def test_selected_blocked_procedures_and_unlinked_high_risks_block_readiness():
    from noesis.audit import workflow

    report = {
        "company": "Acme", "fye": "2025-12-31", "verdicts": [], "refusals": [],
        "procedure_coverage": compile_coverage(_inventory()),
    }
    engagement = workflow.get_engagement(
        {"schema_version": workflow.SCHEMA_VERSION, "engagements": {}}, report)
    workflow.apply_update(engagement, "materiality", "", {
        "amount": 1000, "basis": "income", "rationale": "planning",
    })
    workflow.apply_update(engagement, "stage", "risk_assessment", {
        "status": "complete", "note": "complete",
    })
    workflow.apply_update(engagement, "stage", "controls", {
        "status": "complete", "note": "no reliance",
    })
    workflow.apply_update(engagement, "risk", "manual-risk|override", {
        "manual": True, "title": "Management override", "cycle": "journal_entries",
        "assertion": "occurrence", "level": "significant", "response": "test JEs",
        "procedure_ids": [], "note": "presumed risk", "archived": False,
    })
    for check in workflow.COMPLETION_CHECKS:
        workflow.apply_update(engagement, "completion", check, {
            "done": True, "note": check, "evidence": [],
        })
    result = workflow.readiness(
        report, engagement,
        {"open_count": 0, "review_open_count": 0,
         "invalid_waiver_count": 0, "conclusion": "immaterial"},
        {"ok": True},
    )
    codes = {item["code"] for item in result["blockers"]}
    assert "SELECTED_PROCEDURES_BLOCKED" in codes
    assert "SELECTED_PROCEDURES_PARTIAL" in codes
    assert "HIGH_RISKS_WITHOUT_PROCEDURE" in codes

    # Excluding missing-evidence procedures is allowed only with a rationale.
    for procedure in report["procedure_coverage"]["procedures"]:
        if procedure["status"] != "executable":
            workflow.apply_update(engagement, "procedure", procedure["procedure_id"], {
                "selected": False, "rationale": "outside approved scope",
            })
    risk = engagement["risks"]["manual-risk|override"]
    workflow.apply_update(engagement, "risk", "manual-risk|override", {
        **risk, "procedure_ids": ["ap.document_chain"],
    })
    workflow.apply_update(engagement, "team", "", {
        "preparer": "Auditor A", "reviewer": "Manager B",
        "engagement_partner": "Partner C",
    })
    final = workflow.readiness(
        report, engagement,
        {"open_count": 0, "review_open_count": 0,
         "invalid_waiver_count": 0, "conclusion": "immaterial"},
        {"ok": True},
    )
    assert final["ready"] is True
