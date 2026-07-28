# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""Evidence packet (receipt v2): portable, sealed, reperformable handoff."""

import copy

from noesis.audit.evidence_packet import (
    _SEAL_DISCLAIMER,
    build_engagement_packet,
    render_workpaper,
)
from noesis.audit.structural import content_hash


def _report():
    from noesis.audit.unified import unify
    from noesis.seam.verdict import SeamVerdict

    struct = SeamVerdict(
        domain="rockwood_structural", key=("triage_disbursement", "P9"),
        verdict="ORPHAN", policy="rockwood.structural_triage_v1",
        sources=("Payments:9",), score=5000.0,
        reason="payment P9 references no observed voucher",
        evidence={
            "finding_class": "EXPECTED_BUT_MISSING",
            "mechanism": "komposos_categorical_composition_find_paths",
            "entity": "vendor:V1",
            "source_rows": [{"table": "Payments", "row": 9, "record_id": "P9",
                             "content_hash": "a" * 64}],
            "limits": "not a proved exception",
        },
    )
    return unify([struct], [{"procedure": "payment_to_gl_coherence",
                             "reason": "no GL file", "cycle": "payables"}],
                 "Acme", "2023-12-31").to_dict()


def test_packet_bundles_receipt_lineage_and_seals_itself(tmp_path):
    report = _report()
    packet = build_engagement_packet(
        report, dispo_path=tmp_path / "d.json", trail_path=tmp_path / "t.jsonl",
        workflow_path=tmp_path / "workflow.json")

    assert packet["packet_version"] == "noesis-evidence-packet-v2"
    assert len(packet["findings"]) == 1
    f = packet["findings"][0]
    # The full sealed receipt travels with the finding.
    assert len(f["receipt"]["receipt_id"]) == 64
    assert f["classification"] == {
        "finding_class": "EXPECTED_BUT_MISSING", "cycle": "payables",
        "assertion": "occurrence", "phase": "substantive", "class": "structural"}
    # Source-row lineage and stated limits are carried.
    assert f["source_lineage"][0]["record_id"] == "P9"
    assert f["limits"] == "not a proved exception"
    assert f["disposition"]["status"] == "undisposed"
    # Refusals and honest disclaimer travel too.
    assert any("gl" in (r.get("procedure") or "").lower() for r in packet["refusals"])
    assert "does not authenticate the source" in packet["limits"]
    assert packet["audit_workflow"]["readiness"]["ready"] is False

    # The packet is content-sealed over everything else.
    check = copy.deepcopy(packet)
    seal = check.pop("packet_seal")
    assert content_hash(check) == seal and len(seal) == 64


def test_disposition_and_its_trail_entries_are_embedded(tmp_path):
    from noesis.audit.engagement_view import _finding_id, dispose

    report = _report()
    dispo, tr = tmp_path / "d.json", tmp_path / "t.jsonl"
    fid = _finding_id(report["company"], report["verdicts"][0]["verdict"])

    dispose(fid, "unadjusted", "confirmed missing voucher", dispo_path=dispo, trail_path=tr)
    packet = build_engagement_packet(
        report, dispo_path=dispo, trail_path=tr,
        workflow_path=tmp_path / "workflow.json")

    disp = packet["findings"][0]["disposition"]
    assert disp["status"] == "unadjusted" and disp["note"] == "confirmed missing voucher"
    # The hash-chained trail entry for THIS finding is embedded and self-verifying.
    assert len(disp["trail"]) == 1
    entry = disp["trail"][0]
    assert entry["event"]["finding_id"] == fid and len(entry["entry_hash"]) == 64
    assert packet["trail"]["ok"] is True
    assert packet["disposition_summary"].get("unadjusted") == 1


def test_workpaper_is_self_contained_and_shows_the_finding(tmp_path):
    report = _report()
    packet = build_engagement_packet(
        report, dispo_path=tmp_path / "d.json", trail_path=tmp_path / "t.jsonl",
        workflow_path=tmp_path / "workflow.json", materiality=1_000_000)
    html = render_workpaper(packet)

    assert html.lstrip().startswith("<!doctype html>")
    assert "Workpaper — Acme" in html
    assert "no observed voucher" in html          # the finding reason
    assert "P9" in html                           # source lineage
    assert "Summary of Audit Differences" in html  # materiality was supplied
    assert "Completion blocked" in html
    assert "not an audit opinion" in html
    assert packet["packet_seal"] in html          # the seal is printed
    assert "http://" not in html and "https://" not in html
    assert _SEAL_DISCLAIMER.split(";")[0][:20] in html


def test_completion_evidence_hashes_flow_into_packet_and_workpaper(tmp_path):
    from noesis.audit import workflow

    report = _report()
    state = tmp_path / "workflow.json"
    trail = tmp_path / "trail.jsonl"
    workflow.update(
        report, "completion", "subsequent_events", {
            "done": True,
            "note": "SE-1 through report date",
            "evidence": [{
                "name": "subsequent-events.pdf", "size": 2048,
                "sha256": "b" * 64, "media_type": "application/pdf",
            }],
        }, state_path=state, trail_path=trail,
    )
    packet = build_engagement_packet(
        report, dispo_path=tmp_path / "d.json", trail_path=trail,
        workflow_path=state)
    completion = packet["audit_workflow"]["completion"]["subsequent_events"]
    assert completion["done"] is True
    assert completion["evidence"][0]["sha256"] == "b" * 64
    html = render_workpaper(packet)
    assert "SE-1 through report date" in html
    assert "subsequent-events.pdf:bbbbbbbbbbbb" in html
