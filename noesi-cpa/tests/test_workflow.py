# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""End-to-end human-in-the-loop audit stage workflow."""

from noesis.audit import workflow
from noesis.audit.engagement_view import (
    _finding_id,
    dispose,
    update_workflow_decision,
    workflow_snapshot,
)
from noesis.audit.unified import unify
from noesis.seam.verdict import SeamVerdict


def _report() -> dict:
    risk = SeamVerdict(
        domain="audit", key=("risk", "R1"), verdict="TENSION",
        policy="audit.journal_entries", sources=("ledger", "risk_policy"),
        reason="unusual journal-entry pattern", evidence={"kind": "risk"},
    )
    control = SeamVerdict(
        domain="audit", key=("control", "C1"), verdict="TENSION",
        policy="audit.payables", sources=("payments", "control_policy"),
        reason="creator and approver are the same actor",
        evidence={"check": "segregation_of_duties",
                  "finding_class": "CONTROL_OBSERVATION"},
    )
    exception = SeamVerdict(
        domain="audit", key=("payables", "E1"), verdict="CLASH",
        policy="audit.payables", sources=("recorded", "audit_evidence"),
        score=1200.0, reason="amount does not agree",
        evidence={"kind": "exception", "account": "Accounts Payable"},
    )
    return unify(
        [risk, control, exception],
        [{"procedure": "bank_clearing", "cycle": "cash",
          "reason": "bank feed not supplied"}],
        "Acme", "2025-12-31",
    ).to_dict()


def test_workflow_fails_closed_then_reaches_auditor_readiness(tmp_path):
    report = _report()
    state = tmp_path / "workflow.json"
    dispositions = tmp_path / "dispositions.json"
    decision_trail = tmp_path / "trail.jsonl"

    initial = workflow_snapshot(
        report, state_path=state, dispo_path=dispositions,
        trail_path=decision_trail,
    )
    assert initial["readiness"]["ready"] is False
    codes = {b["code"] for b in initial["readiness"]["blockers"]}
    assert {"MATERIALITY_NOT_SET", "RISKS_UNASSESSED", "CONTROLS_UNASSESSED",
            "MISSTATEMENTS_UNRESOLVED", "SCOPE_ITEMS_UNRESOLVED"} <= codes

    risk_id = initial["risks"][0]["id"]
    control_id = initial["controls"][0]["id"]
    scope_key = initial["scope"][0]["id"]
    exception = next(i for i in report["verdicts"]
                     if i["verdict"]["key"][-1] == "E1")
    dispose(_finding_id(report["company"], exception["verdict"]), "cleared",
            dispo_path=dispositions, trail_path=decision_trail)

    def put(section, key, values):
        return update_workflow_decision(
            report, section, key, values, state_path=state,
            dispo_path=dispositions, trail_path=decision_trail,
        )

    put("materiality", "", {"amount": 5000, "basis": "normalized income",
                             "rationale": "planning judgment"})
    put("risk", risk_id, {"level": "high", "response": "test all manual JEs",
                          "note": "magnitude and override risk"})
    put("stage", "risk_assessment", {"status": "complete", "note": "risks assessed"})
    put("control", control_id, {
        "design": "effective", "implementation": "implemented",
        "operating_effectiveness": "effective", "reliance": True,
        "note": "population test and walkthrough completed",
    })
    put("stage", "controls", {"status": "complete", "note": "controls assessed"})
    put("scope", scope_key, {"status": "resolved",
                             "note": "alternative bank procedure completed"})
    for check in workflow.COMPLETION_CHECKS:
        put("completion", check, {
            "done": True, "note": f"workpaper {check} reviewed", "evidence": [],
        })

    final = workflow_snapshot(
        report, state_path=state, dispo_path=dispositions,
        trail_path=decision_trail,
    )
    assert final["sad"]["conclusion"] == "immaterial"
    assert final["readiness"]["ready"] is True
    assert final["readiness"]["status"] == "ready_for_auditor_evaluation"
    assert final["readiness"]["report_implication"] == "unmodified_opinion_candidate"
    assert final["trail"]["ok"] is True
    assert all(item["done"] for item in final["completion"].values())


def test_control_reliance_requires_effective_operation(tmp_path):
    report = _report()
    state = workflow.load(tmp_path / "missing.json")
    engagement = workflow.get_engagement(state, report)
    control_id = _finding_id(report["company"], report["verdicts"][1]["verdict"])
    workflow.apply_update(engagement, "control", control_id, {
        "design": "effective", "implementation": "implemented",
        "operating_effectiveness": "not_tested", "reliance": True,
    })
    result = workflow.readiness(
        report, engagement,
        {"undisposed": 0, "open_count": 0, "invalid_waiver_count": 0,
         "conclusion": "immaterial"},
        {"ok": True},
    )
    assert any(b["code"] == "CONTROL_RELIANCE_UNSUPPORTED"
               for b in result["blockers"])


def test_manual_risks_and_controls_are_routed_and_can_be_archived(tmp_path):
    report = _report()
    state = tmp_path / "workflow.json"
    dispositions = tmp_path / "dispositions.json"
    decision_trail = tmp_path / "trail.jsonl"

    def put(section, key, values):
        return update_workflow_decision(
            report, section, key, values, state_path=state,
            dispo_path=dispositions, trail_path=decision_trail,
        )

    risk_id = "manual-risk|override"
    put("risk", risk_id, {
        "manual": True, "title": "Management override of revenue cutoff",
        "cycle": "revenue_ar", "assertion": "cutoff", "level": "significant",
        "response": "test year-end manual entries", "note": "presumed fraud risk",
        "archived": False,
    })
    control_id = "manual-control|review"
    current = put("control", control_id, {
        "manual": True, "title": "Controller reviews manual revenue entries",
        "objective": "Prevent unauthorized cutoff entries", "cycle": "revenue_ar",
        "assertion": "authorization", "design": "effective",
        "implementation": "implemented", "operating_effectiveness": "not_tested",
        "reliance": False, "note": "walkthrough complete", "archived": False,
    })
    assert any(item["id"] == risk_id and item["manual"] for item in current["risks"])
    assert any(item["id"] == control_id and item["manual"]
               for item in current["controls"])

    put("risk", risk_id, {
        "manual": True, "title": "Management override of revenue cutoff",
        "cycle": "revenue_ar", "assertion": "cutoff", "level": "significant",
        "response": "test year-end manual entries", "note": "duplicate record",
        "archived": True,
    })
    archived = workflow_snapshot(
        report, state_path=state, dispo_path=dispositions,
        trail_path=decision_trail,
    )
    assert not any(item["id"] == risk_id for item in archived["risks"])


def test_completion_requires_note_or_hashed_evidence(tmp_path):
    import pytest

    engagement = workflow.get_engagement(
        workflow.load(tmp_path / "missing.json"), _report())
    workflow.apply_update(engagement, "completion", "subsequent_events", {
        "done": True, "note": "", "evidence": [],
    })
    result = workflow.readiness(
        _report(), engagement,
        {"open_count": 0, "review_open_count": 0,
         "invalid_waiver_count": 0, "conclusion": "immaterial"},
        {"ok": True},
    )
    assert any(b["code"] == "COMPLETION_EVIDENCE_MISSING"
               for b in result["blockers"])

    with pytest.raises(ValueError, match="sha256"):
        workflow.apply_update(engagement, "completion", "subsequent_events", {
            "done": True, "note": "", "evidence": [
                {"name": "events.pdf", "size": 12, "sha256": "bad"},
            ],
        })
    workflow.apply_update(engagement, "completion", "subsequent_events", {
        "done": True, "note": "", "evidence": [
            {"name": "events.pdf", "size": 12, "sha256": "a" * 64,
             "media_type": "application/pdf"},
        ],
    })
    assert engagement["completion"]["subsequent_events"]["evidence"][0]["size"] == 12


def test_workflow_http_endpoint_persists_decision_and_returns_readiness(tmp_path):
    import json
    import threading
    import urllib.request
    from http.server import ThreadingHTTPServer

    from noesis.audit.engagement_view import make_handler

    report = _report()
    dispo = tmp_path / "dispositions.json"
    decision_trail = tmp_path / "trail.jsonl"
    state = tmp_path / "workflow.json"
    server = ThreadingHTTPServer(
        ("127.0.0.1", 0), make_handler(report, dispo, decision_trail, state))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{server.server_address[1]}"
    try:
        initial = json.loads(urllib.request.urlopen(base + "/api/workflow").read())
        assert initial["readiness"]["ready"] is False
        request = urllib.request.Request(
            base + "/api/workflow", method="POST",
            data=json.dumps({
                "section": "materiality", "key": "",
                "values": {"amount": 5000, "basis": "revenue",
                           "rationale": "planning judgment"},
            }).encode(),
            headers={"Content-Type": "application/json"},
        )
        updated = json.loads(urllib.request.urlopen(request).read())
        assert updated["materiality"]["amount"] == 5000
        assert updated["trail"]["ok"] is True
        persisted = workflow.load(state)
        assert workflow.get_engagement(persisted, report)["materiality"]["basis"] == "revenue"
    finally:
        server.shutdown()
        server.server_close()


def test_evidence_request_requires_independent_review(tmp_path):
    import pytest

    engagement = workflow.get_engagement(
        workflow.load(tmp_path / "missing.json"), _report())
    evidence = [{
        "name": "bank.csv", "size": 4, "sha256": "a" * 64,
        "media_type": "text/csv", "stored_path": "state/evidence/bank.csv",
    }]
    with pytest.raises(ValueError, match="different people"):
        workflow.apply_update(engagement, "evidence_request", "request|bank", {
            "status": "validated", "note": "received", "evidence": evidence,
            "prepared_by": "same auditor", "validation_note": "fields inspected",
            "review_status": "approved", "reviewed_by": "Same Auditor",
        })
    workflow.apply_update(engagement, "evidence_request", "request|bank", {
        "status": "validated", "note": "received", "evidence": evidence,
        "prepared_by": "preparer", "validation_note": "fields inspected",
        "review_status": "approved", "reviewed_by": "reviewer",
        "review_note": "approved for procedure execution",
    })
    assert engagement["evidence_requests"]["request|bank"]["review_status"] == "approved"


def test_http_evidence_upload_is_stored_hashed_and_linked(tmp_path):
    import base64
    import hashlib
    import json
    import threading
    import urllib.request
    from http.server import ThreadingHTTPServer

    from noesis.audit.engagement_view import make_handler
    from noesis.audit.procedures import compile_coverage

    report = _report()
    report["procedure_coverage"] = compile_coverage({
        "Payments": {
            "fields": ["payment_number", "voucher_number", "vendor_number",
                       "payment_amount", "payment_date", "created_by", "approved_by"],
            "rows": 2,
        },
    })
    bank_request = next(item for item in report["procedure_coverage"]["evidence_requests"]
                        if item["item"] == "Bank")
    dispo, decision_trail = tmp_path / "d.json", tmp_path / "trail.jsonl"
    state, evidence_dir = tmp_path / "workflow.json", tmp_path / "evidence"
    server = ThreadingHTTPServer(
        ("127.0.0.1", 0),
        make_handler(report, dispo, decision_trail, state, evidence_dir))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{server.server_address[1]}"
    content = b"bank_txn_id,payment_number,amount,bank_date\nB1,P1,10,2025-01-01\n"
    try:
        upload = urllib.request.Request(
            base + "/api/evidence", method="POST",
            data=json.dumps({
                "request_id": bank_request["request_id"], "name": "bank.csv",
                "media_type": "text/csv",
                "content_base64": base64.b64encode(content).decode("ascii"),
            }).encode(), headers={"Content-Type": "application/json"})
        metadata = json.loads(urllib.request.urlopen(upload).read())
        assert metadata["sha256"] == hashlib.sha256(content).hexdigest()
        assert (evidence_dir / metadata["stored_path"]).read_bytes() == content

        decision = urllib.request.Request(
            base + "/api/workflow", method="POST",
            data=json.dumps({
                "section": "evidence_request", "key": bank_request["request_id"],
                "values": {
                    "status": "validated", "note": "bank export received",
                    "evidence": [metadata], "prepared_by": "Auditor A",
                    "validation_note": "period and required columns inspected",
                    "review_status": "approved", "reviewed_by": "Auditor B",
                    "review_note": "approved",
                },
            }).encode(), headers={"Content-Type": "application/json"})
        snapshot = json.loads(urllib.request.urlopen(decision).read())
        request = next(item for item in snapshot["evidence_requests"]
                       if item["request_id"] == bank_request["request_id"])
        assert request["fulfilled"] is True
        procedure = next(item for item in snapshot["procedures"]
                         if item["procedure_id"] == "cash.bank_clearing")
        # This synthetic report deliberately has no base Payments table. The
        # executor fails closed instead of treating an approved Bank file alone
        # as a completed clearing procedure.
        assert procedure["execution_status"] == "error"
        assert "required fields" in procedure["procedure_run"]["error"]
        assert any(item["code"] == "SELECTED_PROCEDURES_PENDING_RUN"
                   for item in snapshot["readiness"]["blockers"])
    finally:
        server.shutdown()
        server.server_close()


def test_approved_bank_upload_executes_and_run_requires_review(tmp_path):
    import base64

    from noesis.audit.engagement_view import (
        build_client_engagement_view,
        store_evidence_upload,
    )

    def write(name, text):
        path = tmp_path / name
        path.write_text(text, encoding="utf-8")
        return str(path)

    report = build_client_engagement_view({
        "Vendors": write("vendors.csv", "vendor_number,vendor_name\nV1,Alpha\n"),
        "Purchase_orders": write(
            "po.csv", "po_number,vendor_number,po_amount,po_date\nPO1,V1,30,2025-01-01\n"),
        "Vouchers": write(
            "vouchers.csv", "voucher_number,po_number,vendor_number,voucher_amount,voucher_date\nI1,PO1,V1,30,2025-01-02\n"),
        "Payments": write(
            "payments.csv", "payment_number,voucher_number,vendor_number,payment_amount,payment_date,created_by,approved_by\nP1,I1,V1,10,2025-01-03,A,B\nP2,I1,V1,20,2025-01-03,A,B\n"),
    }, company="Acme", fye="2025-12-31")
    bank_request = next(item for item in report["procedure_coverage"]["evidence_requests"]
                        if item["item"] == "Bank")
    state, dispo = tmp_path / "workflow.json", tmp_path / "dispositions.json"
    decision_trail, evidence_dir = tmp_path / "trail.jsonl", tmp_path / "evidence"
    bank = b"bank_txn_id,payment_number,amount,bank_date\nB1,P1,10,2025-01-04\n"
    metadata = store_evidence_upload(
        report, bank_request["request_id"], "bank.csv", "text/csv",
        base64.b64encode(bank).decode("ascii"), evidence_dir=evidence_dir,
        trail_path=decision_trail)
    snapshot = update_workflow_decision(
        report, "evidence_request", bank_request["request_id"], {
            "status": "validated", "note": "independent bank export",
            "evidence": [metadata], "prepared_by": "Auditor A",
            "validation_note": "period, row count, and required fields checked",
            "review_status": "approved", "reviewed_by": "Auditor B",
            "review_note": "approved for clearing test",
        }, state_path=state, dispo_path=dispo, trail_path=decision_trail,
        evidence_dir=evidence_dir)
    procedure = next(item for item in snapshot["procedures"]
                     if item["procedure_id"] == "cash.bank_clearing")
    assert procedure["execution_status"] == "completed"
    run = next(item for item in snapshot["procedure_runs"]
               if item["procedure_id"] == "cash.bank_clearing")
    assert run["summary"]["population"] == 2
    assert run["summary"]["exceptions"] == 1
    assert len(run["findings"]) == 1
    assert "P2" in run["findings"][0]["verdict"]["reason"]
    assert any(item["code"] == "PROCEDURE_RUN_REVIEW_PENDING"
               for item in snapshot["readiness"]["blockers"])

    reviewed = update_workflow_decision(
        report, "procedure_run", "cash.bank_clearing", {
            "review_status": "approved", "reviewed_by": "Manager",
            "review_note": "input, population, and exception inspected",
        }, state_path=state, dispo_path=dispo, trail_path=decision_trail,
        evidence_dir=evidence_dir)
    assert not any(item["code"] == "PROCEDURE_RUN_REVIEW_PENDING"
                   and "cash.bank_clearing" in item.get("items", [])
                   for item in reviewed["readiness"]["blockers"])

    rerun = update_workflow_decision(
        report, "procedure_rerun", "cash.bank_clearing", {
            "requested_by": "Manager", "reason": "reperform after review note",
        }, state_path=state, dispo_path=dispo, trail_path=decision_trail,
        evidence_dir=evidence_dir)
    latest = next(item for item in rerun["procedure_runs"]
                  if item["procedure_id"] == "cash.bank_clearing")
    history = rerun["procedure_run_history"]["cash.bank_clearing"]
    assert len(history) == 2
    assert latest["run_id"] != run["run_id"]
    assert latest["supersedes_run_id"] == run["run_id"]
    assert history[0]["run_id"] == run["run_id"]
    assert history[0]["review_status"] == "approved"
    assert latest["review_status"] == "not_reviewed"
