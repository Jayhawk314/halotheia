# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""Unified engagement spine: cycle x assertion x phase x class process mapping."""

from pathlib import Path

import pytest

from noesis.audit.unified import (
    AUDIT_PHASES,
    classify_verdict,
    unified_ap_audit,
    unified_cycle_audit,
    unify,
)
from noesis.seam.verdict import SeamVerdict


def _v(policy, verdict, evidence, sources, domain="apollo_audit", key=("k", "1"),
       reason=""):
    return SeamVerdict(domain=domain, key=key, verdict=verdict, policy=policy,
                       sources=sources, reason=reason, evidence=evidence)


def test_classify_maps_each_engine_to_the_process():
    cases = {
        # cycle recompute exception -> substantive, payables
        "cycle_exc": (_v("audit.payables", "CLASH", {"kind": "exception"},
                         ("recorded", "audit_evidence")),
                      {"cycle": "payables", "class": "exception", "phase": "substantive"}),
        # journal-entry risk indicator -> risk_assessment
        "je_risk": (_v("audit.journal_entries", "TENSION", {"kind": "risk"},
                       ("recorded", "audit_evidence")),
                    {"cycle": "journal_entries", "class": "risk",
                     "phase": "risk_assessment"}),
        # structural missing document -> substantive, occurrence
        "struct_orphan": (_v("rockwood.structural_triage_v1", "ORPHAN",
                             {"finding_class": "EXPECTED_BUT_MISSING"}, ("Payments:5",),
                             domain="rockwood_structural"),
                          {"cycle": "payables", "class": "structural",
                           "phase": "substantive", "assertion": "occurrence"}),
        # cleared coherence batch -> substantive, coherence_pass
        "cleared": (_v("rockwood.structural_triage_v1", "AGREE",
                       {"finding_class": "COMPOSES"}, ("Purchase_orders", "Vouchers", "Payments"),
                       domain="rockwood_structural"),
                    {"class": "coherence_pass", "phase": "substantive"}),
        # segregation of duties -> controls, authorization
        "control": (_v("acl.ap_script_v1", "TENSION", {"check": "segregation_of_duties"},
                       ("acl_ap_script", "client_records"), domain="rockwood_acl_baseline"),
                    {"class": "control", "phase": "controls", "assertion": "authorization"}),
        # financial-statement analytic -> completion
        "fs": (_v("fs.beneish_m_1999", "TENSION", {}, ("as_reported", "recomputed"),
                  domain="fs"),
               {"cycle": "financial_statements", "phase": "completion"}),
    }
    for name, (verdict, expected) in cases.items():
        tags = classify_verdict(verdict)
        for field, value in expected.items():
            assert tags[field] == value, f"{name}.{field}: {tags[field]} != {value}"


def test_unify_preserves_sealed_receipt_and_orders_phases():
    v = _v("audit.payables", "CLASH", {"kind": "exception"},
           ("recorded", "audit_evidence"))
    report = unify([v], [{"procedure": "x", "cycle": "cash"}], "Acme", "2023-12-31")
    item = report.tagged[0]
    assert item["receipt_id"] == v.receipt_id            # seal preserved, not re-hashed
    assert "tags" not in item["verdict"]["evidence"]     # tags are an overlay
    view = report.process_view()
    assert list(view).index("substantive") < list(view).index("scope")
    assert set(view) <= set(AUDIT_PHASES)


_ACL = Path("data/external/audit/acl_sample/extracted/ACL_Rockwood/ACL_Rockwood.ACL")


@pytest.mark.skipif(not _ACL.exists(), reason="Rockwood corpus not present")
def test_unified_ap_audit_on_rockwood_builds_process_view():
    from noesis.audit.rockwood import read_tables

    report = unified_ap_audit(read_tables(str(_ACL)), company="Rockwood")
    s = report.summary()
    assert "payables" in s["cycles"]
    assert s["by_class"].get("structural", 0) > 0
    assert s["by_class"].get("coherence_pass", 0) >= 1     # the sealed CLEARED batch
    view = report.process_view()
    assert "payables" in view["substantive"]
    assert "payables" in view["controls"]
    assert any("gl" in (r.get("procedure") or "").lower() for r in report.refusals)


@pytest.mark.skipif(not _ACL.exists(), reason="Rockwood corpus not present")
def test_unified_cycle_audit_spans_multiple_cycles():
    from noesis.audit.reconstruct import build_apollo

    report = unified_cycle_audit(build_apollo())
    s = report.summary()
    assert len(s["cycles"]) >= 3                            # multiple audit cycles
    assert "exception" in s["by_class"]
    assert "risk" in s["by_class"]
    view = report.process_view()
    assert "substantive" in view and "risk_assessment" in view
