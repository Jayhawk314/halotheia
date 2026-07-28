# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""Review register and sealed workpaper snapshot identity."""

from noesis.audit.review import snapshot_hash, source_register


def test_source_register_routes_ingested_and_incremental_evidence_for_approval():
    report = {"source_files": [{
        "table": "Payments", "source_file": "payments.csv", "sha256": "a" * 64,
        "rows_loaded": 12, "control_total": 450.0,
        "column_map": {"payment_number": "Payment ID"},
    }]}
    engagement = {
        "data_approvals": {},
        "procedure_runs": {"cash.bank_clearing": {
            "inputs": [{"role": "Bank", "name": "bank.csv", "sha256": "b" * 64,
                        "rows": 10, "column_map": {"bank_txn_id": "Bank ID"}}],
        }},
    }
    sources = source_register(report, engagement)
    assert {item["role"] for item in sources} == {"Payments", "Bank"}
    assert all(item["requires_transformation_approval"] for item in sources)
    assert all(item["fingerprint_kind"] == "file_sha256" for item in sources)


def test_snapshot_hash_excludes_lock_envelope_but_covers_audit_state():
    base = {"materiality": {"amount": 5000}, "readiness": {"ready": True},
            "workpaper_lock": {"status": "unlocked"}, "lock_history": []}
    locked = {**base, "workpaper_lock": {"status": "locked", "locked_by": "Manager"},
              "lock_history": [{"status": "locked"}]}
    assert snapshot_hash(base) == snapshot_hash(locked)
    changed = {**base, "materiality": {"amount": 6000}}
    assert snapshot_hash(base) != snapshot_hash(changed)
