# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

from __future__ import annotations

from halotheia import CouncilWiring, DecisionState, WiringLab
from halotheia.audit_policy import AuditDisagreementPolicy, audit_bucket
from halotheia.rockwood_audit import build_rockwood_court


def item(verdict, key, policy, cls, *, entity=None, detectors=None, receipt=None):
    evidence = {}
    if entity:
        evidence["entity"] = entity
    if detectors is not None:
        evidence["contributing_detectors"] = detectors
    return {
        "receipt_id": receipt or f"r-{verdict}-{key[-1]}",
        "tags": {"class": cls},
        "verdict": {
            "key": list(key), "verdict": verdict, "policy": policy,
            "sources": ["fixture"], "score": 1.0, "reason": f"{verdict} {key}",
            "evidence": evidence, "receipt_id": receipt or f"r-{verdict}-{key[-1]}",
        },
    }


def report_fixture():
    vendor = "VN-1"
    return {
        "verdicts": [
            item("ORPHAN", ("triage_disbursement", "P-1"),
                 "rockwood.structural_triage_v1", "structural",
                 entity=f"vendor:{vendor}"),
            item("TENSION", ("fused_entity", f"vendor:{vendor}"),
                 "rockwood.structural_fusion_v1", "structural",
                 entity=f"vendor:{vendor}", detectors=[{
                     "detector": "cleared_coherence",
                     "finding_key": ["triage_cleared", f"vendor:{vendor}"],
                     "reason": "12 clean compositions",
                 }], receipt="fusion-seal"),
            item("AGREE", ("triage_cleared_batch",),
                 "rockwood.structural_triage_v1", "coherence_pass"),
            item("ORPHAN", ("Shipments.customer_number->Customers", "S-1", "C-X"),
                 "rockwood.referential_integrity_v1", "exception"),
        ],
        "refusals": [
            {"procedure": "bank_clearing", "reason": "no bank feed", "cycle": "cash"},
        ],
    }


def test_rockwood_court_groups_receipts_by_entity_and_preserves_disagreement():
    court = build_rockwood_court(report_fixture(), vendor_master={"VN-1"})
    lab = WiringLab(
        court.gates,
        policy=AuditDisagreementPolicy(baseline=(), deep=()),
    )
    vendor = next(case for case in court.cases if case.entity == "vendor:VN-1")
    decision = lab.evaluate(vendor.claim, CouncilWiring()).decision
    assert decision.state == DecisionState.QUARANTINE
    assert audit_bucket(decision.state, decision.reasons) == "disagreement"
    assert {receipt.engine for receipt in decision.receipts} == {
        "referential", "structural", "fusion"
    }
    assert any(receipt.witness["receipt_id"] == "fusion-seal" for receipt in decision.receipts)


def test_clear_batch_accepts_and_refusal_quarantines():
    court = build_rockwood_court(report_fixture(), vendor_master={"VN-1"})
    lab = WiringLab(court.gates, policy=AuditDisagreementPolicy(baseline=(), deep=()))
    by_entity = {case.entity: case for case in court.cases}

    clear = lab.evaluate(by_entity["batch:triage_cleared"].claim, CouncilWiring()).decision
    refused = lab.evaluate(by_entity["scope:bank_clearing"].claim, CouncilWiring()).decision
    assert (clear.state, audit_bucket(clear.state, clear.reasons)) == (
        DecisionState.ACCEPT, "cleared"
    )
    assert (refused.state, audit_bucket(refused.state, refused.reasons)) == (
        DecisionState.QUARANTINE, "research"
    )


def test_unopposed_missing_customer_is_exception_not_disagreement():
    court = build_rockwood_court(report_fixture(), vendor_master={"VN-1"})
    lab = WiringLab(court.gates, policy=AuditDisagreementPolicy(baseline=(), deep=()))
    case = next(case for case in court.cases if case.entity == "customer:C-X")
    decision = lab.evaluate(case.claim, CouncilWiring()).decision
    assert decision.state == DecisionState.REJECT
    assert audit_bucket(decision.state, decision.reasons) == "exception"

