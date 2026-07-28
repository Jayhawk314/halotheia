# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""Priority 7 independent-validation harness: gates, sealing, and scoring."""

import json
from datetime import date
from types import SimpleNamespace as NS

import pytest

from noesis.audit.validation import (
    MANIFEST_SCHEMA,
    _score,
    detector_fingerprint,
    load_external_manifest,
    manifest_hash,
    run_independent_validation,
    seal_manifest,
    wilson_interval,
)


def table(records):
    return NS(records=records, refused_fields=())


def _engagement():
    """A minimal AP engagement: one clean chain (control) + one broken (anomaly)."""
    return {
        "Purchase_orders": table([
            {"po_number": "PO-CLEAN", "vendor_number": "VC",
             "po_amount": 100.0, "po_date": date(2020, 1, 1)},
        ]),
        "Vouchers": table([
            {"voucher_number": "VO-CLEAN", "po_number": "PO-CLEAN",
             "vendor_number": "VC", "voucher_amount": 100.0,
             "voucher_date": date(2020, 1, 2)},
        ]),
        "Payments": table([
            {"payment_number": "PAY-CLEAN", "voucher_number": "VO-CLEAN",
             "vendor_number": "VC", "payment_amount": 100.0,
             "payment_date": date(2020, 1, 3)},
            {"payment_number": "PAY-BROKEN", "voucher_number": "VO-GONE",
             "vendor_number": "VB", "payment_amount": 50.0,
             "payment_date": date(2020, 1, 3)},
        ]),
    }


def _manifest(author="External Auditor LLC", blind_ack=True, conditions=None):
    data = {
        "schema": MANIFEST_SCHEMA,
        "author": author,
        "authored_at": "2026-07-15T00:00:00Z",
        "engagement": "SYNTH-1",
        "blind_ack": blind_ack,
        "detector_fingerprint_ack": "BLIND",
        "conditions": conditions if conditions is not None else [
            {"id": "A1", "expected": "anomaly", "tokens": ["PAY-BROKEN"],
             "pattern": "missing_document"},
            {"id": "C1", "expected": "control", "tokens": ["PAY-CLEAN"],
             "pattern": "clean_chain"},
        ],
    }
    data["manifest_hash"] = manifest_hash(data)
    return data


def test_detector_fingerprint_is_stable_hex():
    a = detector_fingerprint()
    b = detector_fingerprint()
    assert len(a["fingerprint"]) == 64
    assert a["fingerprint"] == b["fingerprint"]
    assert "noesis/audit/triage.py" in a["files"]
    assert a["source_count"] == len(a["files"])
    assert "MISSING" not in a["files"].values()


def test_detector_fingerprint_fails_closed_on_missing_sources(tmp_path):
    with pytest.raises(FileNotFoundError, match="fingerprint is incomplete"):
        detector_fingerprint(tmp_path)


def test_manifest_seal_round_trips_and_rejects_tampering(tmp_path):
    m = _manifest()
    path = tmp_path / "m.json"
    path.write_text(json.dumps(m), encoding="utf-8")
    loaded = load_external_manifest(path)
    assert loaded["manifest_hash"] == m["manifest_hash"]

    tampered = dict(m)
    tampered["conditions"] = m["conditions"][:1]  # drop a condition, keep old hash
    path.write_text(json.dumps(tampered), encoding="utf-8")
    with pytest.raises(ValueError):
        load_external_manifest(path)

    unsealed = dict(m)
    unsealed.pop("manifest_hash")
    path.write_text(json.dumps(unsealed), encoding="utf-8")
    with pytest.raises(ValueError, match="missing required field: manifest_hash"):
        load_external_manifest(path)

    assert len(seal_manifest(path)) == 64
    assert load_external_manifest(path)["manifest_hash"] == manifest_hash(unsealed)

    bad_bool = dict(m, blind_ack="false")
    bad_bool["manifest_hash"] = manifest_hash(bad_bool)
    path.write_text(json.dumps(bad_bool), encoding="utf-8")
    with pytest.raises(ValueError, match="JSON boolean"):
        load_external_manifest(path)

    bad_schema = dict(m, schema="something-else")
    bad_schema.pop("manifest_hash", None)
    path.write_text(json.dumps(bad_schema), encoding="utf-8")
    with pytest.raises(ValueError):
        load_external_manifest(path)


def test_wilson_interval_brackets_the_point_estimate():
    lo, hi = wilson_interval(1, 1)
    assert 0.0 < lo < hi <= 1.0
    assert wilson_interval(0, 0) is None


def test_same_author_run_is_not_independent():
    report = run_independent_validation(
        _engagement(), _manifest(author="noesi project"), "noesi project"
    )
    assert report["independent"] is False
    assert report["validation_status"] == "NOT_INDEPENDENT_SAME_AUTHOR"
    assert report["accuracy_claim_allowed"] is False


def test_missing_blind_ack_is_not_independent():
    report = run_independent_validation(
        _engagement(), _manifest(blind_ack=False), "noesi project"
    )
    assert report["independent"] is False
    assert report["validation_status"] == "NOT_INDEPENDENT_NO_BLIND_ACK"


def test_stale_detector_fingerprint_is_not_independent():
    manifest = _manifest()
    manifest["detector_fingerprint_ack"] = "0" * 64
    manifest["manifest_hash"] = manifest_hash(manifest)
    report = run_independent_validation(_engagement(), manifest, "noesi project")
    assert report["independent"] is False
    assert report["validation_status"] == "NOT_INDEPENDENT_FINGERPRINT_MISMATCH"
    assert report["manifest"]["detector_fingerprint_ack_valid"] is False


def test_condition_tokens_must_cooccur_in_one_finding():
    class Finding:
        def __init__(self, token):
            self.token = token

        def to_dict(self):
            return {"token": self.token}

    score = _score(
        [Finding("TOKEN-A"), Finding("TOKEN-B")],
        [{"id": "A1", "expected": "anomaly",
          "tokens": ["TOKEN-A", "TOKEN-B"]}],
    )
    assert score["true_positive"] == 0
    assert score["false_negative"] == 1


def test_independent_below_minimum_sample_detects_without_allowing_claim():
    report = run_independent_validation(
        _engagement(), _manifest(), "noesi project"
    )
    # Author differs and blind_ack is set -> independent, but only 1 anomaly / 1
    # control, so no accuracy claim is permitted.
    assert report["independent"] is True
    assert report["accuracy_claim_allowed"] is False
    assert report["validation_status"] == "INDEPENDENT_BELOW_MINIMUM_SAMPLE"
    assert report["minimum_sample_met"] is False

    combined = report["scores"]["combined"]
    assert combined["true_positive"] == 1      # PAY-BROKEN caught
    assert combined["false_positive"] == 0     # PAY-CLEAN not flagged
    assert combined["recall"] == 1.0
    assert combined["specificity"] == 1.0
    assert combined["precision_ci95"] is not None
    assert report["scores"]["by_mechanism"]["triage"]["true_positive"] == 1
    # Honest stats + limitations travel with the report.
    assert combined["recall_ci95"] is not None
    assert any("Below minimum sample floor" in lim for lim in report["limitations"])
