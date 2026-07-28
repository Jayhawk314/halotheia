# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""Independent field-engagement provenance and intake validation."""

import hashlib
import json

import pytest

from noesis.audit.field_intake import validate_manifest


def _manifest(tmp_path, *, external=True, digest=None):
    payments = tmp_path / "payments.csv"
    payments.write_text(
        "payment_number,voucher_number,vendor_number,payment_amount,payment_date\n"
        "P1,I1,V1,100,2025-01-02\n", encoding="utf-8")
    sha = digest or hashlib.sha256(payments.read_bytes()).hexdigest()
    manifest = {
        "manifest_version": "noesis-field-engagement-v1",
        "engagement": {"company": "External Co", "fye": "2025-12-31",
                       "currency": "USD"},
        "authorship": {
            "external_to_noesi": external, "prepared_by": "External Auditor",
            "organization": "Independent Firm",
            "declaration": "These exports were obtained independently from the client ERP.",
        },
        "files": [{
            "role": "Payments", "path": "payments.csv", "sha256": sha,
            "source_system": "Client ERP", "extraction_method": "AP report export",
            "period_start": "2025-01-01", "period_end": "2025-12-31",
            "control_total": 100,
        }],
    }
    path = tmp_path / "manifest.json"
    path.write_text(json.dumps(manifest), encoding="utf-8")
    return path


def test_external_manifest_verifies_hash_and_runs_real_ingestion(tmp_path):
    result = validate_manifest(_manifest(tmp_path))
    assert result["ok"] is True
    assert result["verified_files"][0]["sha256_verified"] is True
    lineage = result["ingestion_manifest"]["files"][0]
    assert lineage["table"] == "Payments" and lineage["rows_loaded"] == 1
    assert lineage["control_total"] == 100.0


def test_field_manifest_refuses_repository_or_synthetic_authorship(tmp_path):
    with pytest.raises(ValueError, match="external_to_noesi"):
        validate_manifest(_manifest(tmp_path, external=False))


def test_field_manifest_refuses_changed_source_after_hashing(tmp_path):
    with pytest.raises(ValueError, match="sha256 mismatch"):
        validate_manifest(_manifest(tmp_path, digest="0" * 64))


def test_manifest_serves_only_verified_files_in_the_engagement_view(tmp_path):
    from noesis.audit.engagement_view import build_engagement_view, workflow_snapshot

    report = build_engagement_view(manifest=str(_manifest(tmp_path)))
    assert report["company"] == "External Co"
    intake = report["field_intake"]
    assert intake["ok"] is True and "engagement_object" not in intake
    assert intake["verified_files"][0]["sha256_verified"] is True
    # What the view serves is exactly what intake hash-verified.
    assert report["source_files"][0]["sha256"] == intake["verified_files"][0]["sha256"]
    snapshot = workflow_snapshot(
        report, state_path=tmp_path / "wf.json", dispo_path=tmp_path / "d.json",
        trail_path=tmp_path / "t.jsonl", evidence_dir=tmp_path / "ev")
    assert snapshot["field_intake"]["authorship"]["organization"] == "Independent Firm"


def test_tampered_source_is_refused_at_serve_time(tmp_path):
    from noesis.audit.engagement_view import build_engagement_view

    path = _manifest(tmp_path)
    (tmp_path / "payments.csv").write_text(
        "payment_number,voucher_number,vendor_number,payment_amount,payment_date\n"
        "P1,I1,V1,999999,2025-01-02\n", encoding="utf-8")
    with pytest.raises(ValueError, match="sha256 mismatch"):
        build_engagement_view(manifest=str(path))


def test_manifest_cannot_be_combined_with_demo_sources(tmp_path):
    from noesis.audit.engagement_view import build_engagement_view

    with pytest.raises(ValueError, match="cannot be combined"):
        build_engagement_view(manifest=str(_manifest(tmp_path)), apollo=True)


_PAYMENTS_CSV = (
    "payment_number,voucher_number,vendor_number,payment_amount,payment_date\n"
    "P1,I1,V1,100,2025-01-02\n")


def test_draft_manifest_computes_only_what_bytes_can_prove(tmp_path):
    from noesis.audit.field_intake import draft_manifest

    (tmp_path / "payments.csv").write_text(_PAYMENTS_CSV, encoding="utf-8")
    (tmp_path / "vendors.csv").write_text(
        "vendor_number,vendor_name\nV1,Acme\n", encoding="utf-8")
    (tmp_path / "mystery.csv").write_text("alpha,beta\n1,2\n", encoding="utf-8")
    draft = draft_manifest(tmp_path)
    by_path = {entry["path"]: entry for entry in draft["files"]}
    assert by_path["payments.csv"]["role"] == "Payments"
    assert by_path["vendors.csv"]["role"] == "Vendors"
    assert by_path["mystery.csv"]["role"] == "REPLACE_WITH_ROLE"
    expected = hashlib.sha256((tmp_path / "payments.csv").read_bytes()).hexdigest()
    assert by_path["payments.csv"]["sha256"] == expected
    assert by_path["payments.csv"]["_draft_rows_observed"] == 1
    # Independence and extraction claims are never fabricated by the tool.
    assert draft["authorship"]["external_to_noesi"] is False
    assert draft["authorship"]["declaration"] == ""
    assert by_path["payments.csv"]["source_system"] == ""
    assert by_path["payments.csv"]["control_total"] is None


def test_raw_draft_is_refused_by_the_validator(tmp_path):
    from noesis.audit.field_intake import draft_manifest

    (tmp_path / "payments.csv").write_text(_PAYMENTS_CSV, encoding="utf-8")
    draft = draft_manifest(tmp_path)
    path = tmp_path / "draft.json"
    path.write_text(json.dumps(draft), encoding="utf-8")
    with pytest.raises(ValueError, match="company and fye"):
        validate_manifest(path)
    # Even with the engagement named, the draft's authorship stays refused
    # until a human genuinely declares external provenance.
    draft["engagement"].update(company="External Co", fye="2025-12-31")
    path.write_text(json.dumps(draft), encoding="utf-8")
    with pytest.raises(ValueError, match="external_to_noesi"):
        validate_manifest(path)


def test_completed_draft_passes_the_validator(tmp_path):
    from noesis.audit.field_intake import draft_manifest

    (tmp_path / "payments.csv").write_text(_PAYMENTS_CSV, encoding="utf-8")
    draft = draft_manifest(tmp_path)
    draft["engagement"].update(company="External Co", fye="2025-12-31")
    draft["authorship"] = {
        "external_to_noesi": True, "prepared_by": "External Auditor",
        "organization": "Independent Firm",
        "declaration": "These exports were obtained independently from the client ERP.",
    }
    for entry in draft["files"]:
        entry.update(source_system="Client ERP",
                     extraction_method="AP report export",
                     period_start="2025-01-01", period_end="2025-12-31",
                     control_total=100)
    path = tmp_path / "manifest.json"
    path.write_text(json.dumps(draft), encoding="utf-8")
    result = validate_manifest(path)
    assert result["ok"] is True
    assert result["verified_files"][0]["sha256_verified"] is True
