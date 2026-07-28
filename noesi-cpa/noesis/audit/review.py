# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""Engagement review register, source approvals, and sealed snapshot helpers."""

from __future__ import annotations

import hashlib
import json

from noesis.audit.procedures import inventory_from_tables


def _source_id(role: str, sha256: str, source_file: str) -> str:
    raw = json.dumps([role, sha256, source_file], separators=(",", ":"),
                     ensure_ascii=False).encode("utf-8")
    return "source|" + hashlib.sha256(raw).hexdigest()[:20]


def source_register(report: dict, engagement: dict) -> list[dict]:
    """Return every base and incremental source requiring review."""
    rows: list[dict] = []
    for item in report.get("source_files", []):
        role = str(item.get("table") or item.get("role") or "unassigned")
        sha = str(item.get("sha256") or "")
        source_file = str(item.get("source_file") or "")
        rows.append({
            "source_id": _source_id(role, sha, source_file), "role": role,
            "source_file": source_file, "sha256": sha,
            "fingerprint_kind": "file_sha256" if len(sha) == 64 else "metadata_only",
            "rows": item.get("rows_loaded", item.get("rows_in")),
            "control_total": item.get("control_total"),
            "column_map": item.get("column_map", {}),
            "unmapped_headers": item.get("unmapped_headers", []),
            "requires_transformation_approval": bool(item.get("column_map")),
            "origin": "engagement_ingest",
        })
    if not rows and report.get("_tables"):
        for role, item in inventory_from_tables(report["_tables"]).items():
            source_file = str(item.get("source_file") or role)
            metadata = json.dumps(item, sort_keys=True, default=str,
                                  separators=(",", ":")).encode("utf-8")
            sha = hashlib.sha256(metadata).hexdigest()
            rows.append({
                "source_id": _source_id(role, sha, source_file), "role": role,
                "source_file": source_file, "sha256": sha,
                "fingerprint_kind": "metadata_only", "rows": item.get("rows"),
                "control_total": item.get("control_total"),
                "column_map": {}, "unmapped_headers": [],
                "requires_transformation_approval": False,
                "origin": "bundled_source_metadata",
            })
    for run in engagement.get("procedure_runs", {}).values():
        for item in run.get("inputs", []):
            sha = str(item.get("sha256") or "")
            if not sha:
                continue
            role = str(item.get("role") or item.get("item") or "unassigned")
            source_file = str(item.get("name") or role)
            rows.append({
                "source_id": _source_id(role, sha, source_file), "role": role,
                "source_file": source_file, "sha256": sha,
                "fingerprint_kind": "file_sha256", "rows": item.get("rows"),
                "control_total": item.get("control_total"),
                "column_map": item.get("column_map", {}),
                "unmapped_headers": item.get("refused_fields", []),
                "requires_transformation_approval": True,
                "origin": "approved_evidence_upload",
            })
    unique = {}
    approvals = engagement.get("data_approvals", {})
    for item in rows:
        item["current"] = approvals.get(item["source_id"], {})
        unique[item["source_id"]] = item
    return sorted(unique.values(), key=lambda item: (item["role"], item["source_file"]))


def overlay_run_reviews(runs: dict, reviews: dict) -> dict:
    """Copy immutable runs and attach separately stored reviewer decisions."""
    copied = json.loads(json.dumps(runs))
    for run in copied.values():
        review = reviews.get(run.get("run_id"), {})
        run.update({
            "review_status": review.get("review_status", "not_reviewed"),
            "reviewed_by": review.get("reviewed_by", ""),
            "review_note": review.get("review_note", ""),
            "reviewed_at": review.get("reviewed_at", ""),
        })
    return copied


def snapshot_hash(snapshot: dict) -> str:
    """Canonical identity of the reviewable state immediately before locking."""
    payload = json.loads(json.dumps(snapshot, default=str))
    payload.pop("workpaper_lock", None)
    payload.pop("lock_history", None)
    raw = json.dumps(payload, sort_keys=True, ensure_ascii=False,
                     separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()
