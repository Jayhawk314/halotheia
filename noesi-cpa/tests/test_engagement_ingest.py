# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""Multi-file client AP engagement ingestion + coverage."""

from datetime import date

from noesis.audit.engagement_ingest import (
    engagement_coverage_report,
    ingest_engagement,
)


def _write(tmp_path, name, text):
    path = tmp_path / name
    path.write_text(text, encoding="utf-8")
    return str(path)


def _client_files(tmp_path):
    # Client column names deliberately differ from the canonical schema.
    vendors = _write(tmp_path, "vendors.csv", "Supplier ID,Supplier Name\nVC,Clean Co\n")
    po = _write(tmp_path, "po.csv",
                "PO No,Supplier ID,PO Total,Order Date\nPO1,VC,100.00,2023-01-01\n")
    inv = _write(tmp_path, "invoices.csv",
                 "Invoice No,PO No,Supplier ID,Invoice Amount,Invoice Date\n"
                 "INV1,PO1,VC,100.00,2023-01-02\n")
    pay = _write(tmp_path, "payments.csv",
                 "Payment ID,Invoice No,Supplier ID,Paid Amount,Check Date\n"
                 "PAY1,INV1,VC,100.00,2023-01-03\n"
                 "PAY2,INV-GONE,VC,50.00,2023-01-03\n")
    return {
        "Vendors": vendors, "Purchase_orders": po,
        "Vouchers": inv, "Payments": pay,
    }


def _complete_client_files(tmp_path):
    return {
        "Vendors": _write(
            tmp_path, "vendors-full.csv",
            "Supplier ID,Supplier Name\nVC,Clean Co\n"),
        "Employees": _write(
            tmp_path, "employees-full.csv",
            "Employee ID,Employee Name\nE1,Preparer\nE2,Approver\n"),
        "Purchase_orders": _write(
            tmp_path, "po-full.csv",
            "PO No,Supplier ID,PO Total,Order Date,Created By,Approved By\n"
            "PO1,VC,100.00,2023-01-01,E1,E2\n"),
        "Vouchers": _write(
            tmp_path, "invoices-full.csv",
            "Invoice No,PO No,Supplier ID,Invoice Amount,Invoice Date,Created By,Approved By\n"
            "INV1,PO1,VC,100.00,2023-01-02,E1,E2\n"),
        "Payments": _write(
            tmp_path, "payments-full.csv",
            "Payment ID,Invoice No,Supplier ID,Paid Amount,Check Date,Created By,Approved By\n"
            "PAY1,INV1,VC,100.00,2023-01-03,E1,E2\n"),
        "Bank": _write(
            tmp_path, "bank-full.csv",
            "Txn ID,Payment Number,Amount,Cleared Date\n"
            "BK1,PAY1,100.00,2023-01-04\n"),
        "GL": _write(
            tmp_path, "gl-full.csv",
            "Entry ID,Account,Reference,Amount,Posting Date\n"
            "GL1,2000,PAY1,100.00,2023-01-03\n"),
    }


def test_ingest_maps_renamed_columns_with_lineage(tmp_path):
    eng = ingest_engagement(_client_files(tmp_path), company="Acme", fye="2023-12-31")
    pay = eng.tables["Payments"]
    # Column detection bound the client's headers to canonical fields.
    assert pay.column_map["payment_number"] == "Payment ID"
    assert pay.column_map["voucher_number"] == "Invoice No"
    assert pay.column_map["vendor_number"] == "Supplier ID"
    assert pay.column_map["payment_amount"] == "Paid Amount"
    assert pay.column_map["payment_date"] == "Check Date"
    # Lineage: digest, control total, row numbers, and row hashes are preserved.
    assert len(pay.sha256) == 64
    assert pay.control_total == 150.0
    first = pay.records[0]
    assert first["source_row"] == 2
    assert len(first["source_hash"]) == 64
    assert first["payment_amount"] == 100.0
    assert first["payment_date"] == date(2023, 1, 3)
    # Unmapped canonical fields are recorded as refusals, not invented.
    assert "check_number" in pay.refused_fields
    assert "payment_number" not in pay.refused_fields


def test_coverage_runs_full_engine_and_refuses_absent_procedures(tmp_path):
    eng = ingest_engagement(_client_files(tmp_path), company="Acme")
    report = engagement_coverage_report(eng)

    triage = report["structural_coherence"]["triage"]["stats"]
    assert triage["population"] == 2
    assert triage["cleared"] == 1        # PO1->INV1->PAY1 composes and coheres
    assert triage["research"] == 1       # PAY2 -> missing voucher -> ORPHAN

    # VC has both a broken chain (concern) and a clean one (benign) -> fused.
    fusion = report["structural_coherence"]["fusion"]["stats"]
    assert fusion["entities_fused"] == 1

    assert "Purchase_orders" in report["supported_roles"]
    # No bank/GL supplied: closure refuses those tests rather than faking them.
    refused_procs = {r.get("procedure") for r in report["refused"]}
    assert {"bank_clearing", "gl_posting"} <= refused_procs
    assert report["finding_count"] >= 1


def test_bank_and_gl_feeds_flow_into_closure(tmp_path):
    files = _client_files(tmp_path)
    # Client bank + GL exports with their own column names; P2 never clears the bank.
    files["Bank"] = _write(tmp_path, "bank.csv",
                           "Txn ID,Check Number,Amount,Cleared Date\n"
                           "BK1,PAY1,100.00,2023-01-04\n")
    files["GL"] = _write(tmp_path, "gl.csv",
                         "Entry ID,Account,Reference,Amount,Posting Date\n"
                         "GL1,2000,PAY1,100.00,2023-01-03\n"
                         "GL2,2000,PAY2,50.00,2023-01-03\n")
    report = engagement_coverage_report(ingest_engagement(files, company="Acme"))

    assert {"Bank", "GL"} <= set(report["supported_roles"])
    closure = report["structural_coherence"]["closure"]
    assert closure["bank_present"] and closure["gl_present"]
    assert closure["bank_matched"] == 1          # only PAY1 cleared
    # PAY2 has no bank record -> a closure clearing exception is emitted.
    assert any(
        f.policy == "closure.bank_clearing_v1" and "PAY2" in f.reason
        for f in report["findings"]
    )


def test_missing_required_key_is_refused_not_guessed(tmp_path):
    # A payments file with no payment id column: the key is unmappable.
    pay = _write(tmp_path, "pay.csv",
                 "Invoice No,Supplier ID,Paid Amount,Check Date\n"
                 "INV1,VC,100.00,2023-01-03\n")
    eng = ingest_engagement({"Payments": pay}, company="Acme")
    assert "payment_number" in eng.tables["Payments"].refused_fields
    report = engagement_coverage_report(eng)
    assert any(
        r.get("table") == "Payments" and "payment_number" in r["reason"]
        for r in report["refused"]
    )


def test_client_role_files_open_as_an_operable_stage_engagement(tmp_path):
    from noesis.audit.engagement_view import (
        build_client_engagement_view,
        render_engagement,
        workflow_snapshot,
    )

    files = _client_files(tmp_path)
    report = build_client_engagement_view(
        files, company="Acme Field", fye="2023-12-31")
    assert report["company"] == "Acme Field"
    assert report["fye"] == "2023-12-31"
    assert len(report["source_files"]) == 4
    assert "Payments" in report["input_coverage"]["supported_roles"]
    assert report["summary"]["verdicts"] > 0

    html = render_engagement(report, operable=True, dispositions={})
    for panel in ("planningWorkflow", "coverageWorkflow", "riskWorkflow", "controlsWorkflow",
                  "sad", "completionWorkflow", "scopeWorkflow"):
        assert f'id="{panel}"' in html
    assert "Source-file lineage" in html
    assert "payments.csv" in html

    snapshot = workflow_snapshot(
        report, state_path=tmp_path / "workflow.json",
        dispo_path=tmp_path / "dispositions.json",
        trail_path=tmp_path / "trail.jsonl",
    )
    assert snapshot["engagement_id"] == "Acme Field|2023-12-31"
    assert len(snapshot["source_files"]) == 4
    assert snapshot["procedures"]
    assert snapshot["evidence_requests"]
    assert snapshot["readiness"]["ready"] is False


def test_complete_client_fixture_can_reach_auditor_evaluation(tmp_path):
    from noesis.audit import workflow
    from noesis.audit.engagement_view import (
        build_client_engagement_view,
        update_workflow_decision,
        workflow_snapshot,
    )
    from noesis.audit.evidence_packet import build_engagement_packet

    report = build_client_engagement_view(
        _complete_client_files(tmp_path), company="Acme Complete",
        fye="2023-12-31")
    state = tmp_path / "workflow.json"
    dispositions = tmp_path / "dispositions.json"
    decision_trail = tmp_path / "trail.jsonl"

    def put(section, key, values):
        return update_workflow_decision(
            report, section, key, values, state_path=state,
            dispo_path=dispositions, trail_path=decision_trail,
        )

    put("materiality", "", {
        "amount": 5000, "basis": "5% normalized pre-tax income",
        "rationale": "users and volatility considered",
    })
    put("risk", "manual-risk|revenue-cutoff", {
        "manual": True, "title": "Revenue cutoff",
        "cycle": "revenue_ar", "assertion": "cutoff", "level": "moderate",
        "response": "test transactions around year end", "note": "planned response",
        "procedure_ids": ["ap.document_chain"],
        "archived": False,
    })
    put("stage", "risk_assessment", {
        "status": "complete", "note": "risk assessment reviewed",
    })
    put("control", "manual-control|payment-approval", {
        "manual": True, "title": "Independent payment approval",
        "objective": "Only authorized payments are released", "cycle": "payables",
        "assertion": "authorization", "design": "effective",
        "implementation": "implemented", "operating_effectiveness": "effective",
        "reliance": True, "note": "walkthrough and population fields reviewed",
        "archived": False,
    })
    put("stage", "controls", {
        "status": "complete", "note": "control approach reviewed",
    })
    # Procedures missing evidence/policy are consciously excluded from this
    # fixture's scope; executable procedures remain selected and completed.
    for procedure in report["procedure_coverage"]["procedures"]:
        if procedure["status"] != "executable":
            put("procedure", procedure["procedure_id"], {
                "selected": False,
                "rationale": "not in this fixture; reporting effect evaluated in Scope",
            })
    for refusal in report["refusals"]:
        put("scope", workflow.scope_id(refusal), {
            "status": "resolved", "note": "alternative procedure documented",
        })
    for check in workflow.COMPLETION_CHECKS:
        put("completion", check, {
            "done": True, "note": f"workpaper {check}", "evidence": [],
        })
    put("team", "", {
        "preparer": "Auditor A", "reviewer": "Manager B",
        "engagement_partner": "Partner C",
    })
    sources = workflow_snapshot(
        report, state_path=state, dispo_path=dispositions,
        trail_path=decision_trail)["data_sources"]
    for source in sources:
        put("data_approval", source["source_id"], {
            "extraction_result": "approved",
            "transformation_result": (
                "approved" if source["requires_transformation_approval"]
                else "not_applicable"),
            "prepared_by": "Auditor A", "reviewed_by": "Manager B",
            "extraction_note": "period, rows, and control total agreed",
            "transformation_note": "mapping and coercions reviewed",
        })

    final = workflow_snapshot(
        report, state_path=state, dispo_path=dispositions,
        trail_path=decision_trail)
    assert final["sad"]["review_open_count"] == 0
    assert final["readiness"]["ready"] is True
    assert final["readiness"]["report_implication"] == "unmodified_opinion_candidate"
    locked = put("workpaper_lock", "", {
        "action": "lock", "locked_by": "Manager B",
        "reason": "final engagement review completed",
    })
    assert locked["workpaper_lock"]["status"] == "locked"
    assert len(locked["workpaper_lock"]["snapshot_hash"]) == 64
    import pytest
    with pytest.raises(ValueError, match="locked"):
        put("materiality", "", {
            "amount": 6000, "basis": "changed", "rationale": "not permitted",
        })
    packet = build_engagement_packet(
        report, dispo_path=dispositions, trail_path=decision_trail,
        workflow_path=state)
    assert len(packet["source_files"]) == 7
    assert packet["audit_workflow"]["readiness"]["ready"] is True
    assert packet["audit_workflow"]["procedures"]
    assert packet["audit_workflow"]["evidence_requests"] == []
    assert packet["audit_workflow"]["workpaper_lock"]["status"] == "locked"
    unlocked = put("workpaper_lock", "", {
        "action": "unlock", "unlocked_by": "Partner C",
        "reason": "subsequent information requires superseding work",
    })
    assert unlocked["workpaper_lock"]["status"] == "unlocked"
    assert len(unlocked["lock_history"]) == 1
    assert unlocked["workpaper_lock"]["supersedes_snapshot_hash"] == \
        locked["workpaper_lock"]["snapshot_hash"]
