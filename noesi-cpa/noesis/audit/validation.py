# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""Priority 7 independent-validation harness.

The blind-injection benchmark (`benchmark.py`) is honest development evidence but
is NOT independent: its cases and its detectors are authored in the same project.
This harness supplies the *machinery and protocol* for a genuinely independent
run. It cannot manufacture independence -- that is a property of people and process
-- but it enforces and records the conditions that make a run count, and it refuses
to green-light an accuracy claim when they do not hold.

What it enforces:

* **Detector freeze.** ``detector_fingerprint()`` hashes the detector source before
  the run. The fingerprint is recorded in the report so no one can claim the
  detector was tuned to the cases after seeing them.
* **External, sealed cases.** The label manifest is authored by someone other than
  the detector owner, carries a required content hash, and is read as an opaque file.
  No detector code imports it. The harness passes the tables to the detectors and
  the manifest only to the scorer.
* **Independence gate.** A run is labelled independent only when the manifest author
  differs from the detector author AND the case designer attests they did not tune
  cases to detector internals (``blind_ack``). An accuracy claim is permitted only
  when the run is independent AND meets a minimum sample floor; otherwise the
  report says so. The floor is not represented as a formal power analysis.
* **Honest statistics.** Precision/recall/specificity are reported with Wilson score
  intervals, and every material limitation is listed in the report.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
from math import sqrt
from pathlib import Path
from time import perf_counter

from noesis.audit.benchmark import _existing, _structural_components
from noesis.audit.structural import content_hash


MANIFEST_SCHEMA = "noesis-independent-validation-manifest-v1"
REPORT_SCHEMA = "noesis-independent-validation-report-v1"

# Minimum labelled conditions for an accuracy claim to even be considered. A single
# tiny engagement can never support a field-accuracy claim regardless of the score.
_MIN_ANOMALIES = 10
_MIN_CONTROLS = 10

# The transitive detector surface must be frozen. This is intentionally
# over-inclusive: ingestion, orchestration, dependencies, and the two KOMPOSOS
# algorithms used by the detectors are part of the result-producing pipeline.
_DETECTOR_SOURCES = (
    "noesis/audit/acl.py",
    "noesis/audit/engagement.py",
    "noesis/audit/structural.py",
    "noesis/audit/triage.py",
    "noesis/audit/fusion.py",
    "noesis/audit/rockwood.py",
    "noesis/audit/benchmark.py",
    "noesis/ap/checks.py",
    "noesis/ap/model.py",
    "noesis/ap/verdicts.py",
    "noesis/graphstore.py",
    "noesis/komposos_bridge.py",
    "noesis/seam/verdict.py",
    "KOMPOSOS-V-base/core/category.py",
    "KOMPOSOS-V-base/core/types.py",
    "KOMPOSOS-V-base/core/enrichment.py",
    "KOMPOSOS-V-base/core/persistence.py",
    "KOMPOSOS-V-base/core/hooks.py",
    "KOMPOSOS-V-base/categorical/dempster_shafer.py",
)


def _repo_root() -> Path:
    return Path(__file__).resolve().parents[2]


def detector_fingerprint(root: Path | None = None) -> dict:
    """Content-hash the detector source so the frozen version is provable."""
    root = root or _repo_root()
    files: dict[str, str] = {}
    missing: list[str] = []
    for rel in _DETECTOR_SOURCES:
        path = root / rel
        if path.exists():
            files[rel] = hashlib.sha256(path.read_bytes()).hexdigest()
        else:
            missing.append(rel)
    if missing:
        raise FileNotFoundError(
            "detector fingerprint is incomplete; missing source files: "
            + ", ".join(missing)
        )
    fingerprint = content_hash({"files": files})
    return {
        "fingerprint": fingerprint,
        "source_count": len(files),
        "files": files,
        "frozen_at": datetime.now(timezone.utc).isoformat(),
    }


def manifest_hash(manifest: dict) -> str:
    """Content hash of a manifest, excluding any embedded hash field."""
    payload = {k: v for k, v in manifest.items() if k != "manifest_hash"}
    return content_hash(payload)


def _validated_manifest(data: dict) -> dict:
    """Return a validated copy of a sealed manifest or raise ValueError."""
    data = dict(data)
    if data.get("schema") != MANIFEST_SCHEMA:
        raise ValueError(f"manifest schema must be {MANIFEST_SCHEMA!r}")
    for field in (
        "author", "authored_at", "engagement", "blind_ack",
        "detector_fingerprint_ack", "conditions", "manifest_hash",
    ):
        if field not in data:
            raise ValueError(f"manifest missing required field: {field}")
    for field in ("author", "authored_at", "engagement"):
        if not isinstance(data[field], str) or not data[field].strip():
            raise ValueError(f"manifest field {field!r} must be a non-empty string")
    try:
        datetime.fromisoformat(data["authored_at"].replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError("manifest authored_at must be an ISO-8601 timestamp") from exc
    if type(data["blind_ack"]) is not bool:
        raise ValueError("manifest blind_ack must be a JSON boolean")
    ack = data["detector_fingerprint_ack"]
    if not isinstance(ack, str) or not ack.strip():
        raise ValueError("manifest detector_fingerprint_ack must be BLIND or a SHA-256")
    if ack != "BLIND" and (
        len(ack) != 64 or any(char not in "0123456789abcdef" for char in ack.lower())
    ):
        raise ValueError("manifest detector_fingerprint_ack must be BLIND or a SHA-256")
    if not isinstance(data["conditions"], list) or not data["conditions"]:
        raise ValueError("manifest conditions must be a non-empty list")
    ids: set[str] = set()
    for cond in data["conditions"]:
        if not isinstance(cond, dict):
            raise ValueError("each condition must be an object")
        condition_id = cond.get("id")
        if not isinstance(condition_id, str) or not condition_id.strip():
            raise ValueError("each condition needs a non-empty id")
        if condition_id in ids:
            raise ValueError(f"duplicate condition id: {condition_id}")
        ids.add(condition_id)
        if cond.get("expected") not in ("anomaly", "control"):
            raise ValueError("each condition needs expected in {anomaly, control}")
        tokens = cond.get("tokens")
        if (
            not isinstance(tokens, list) or not tokens
            or any(not isinstance(token, str) or not token for token in tokens)
        ):
            raise ValueError("each condition needs non-empty string tokens")
    computed = manifest_hash(data)
    claimed = data.get("manifest_hash")
    if claimed != computed:
        raise ValueError("manifest_hash does not match manifest content")
    data["manifest_hash"] = computed
    return data


def load_external_manifest(path: str | Path) -> dict:
    """Load and validate an externally authored, sealed label manifest."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    return _validated_manifest(data)


def seal_manifest(path: str | Path) -> str:
    """Seal a completed manifest in place; intended for the case designer."""
    path = Path(path)
    data = json.loads(path.read_text(encoding="utf-8"))
    data["manifest_hash"] = manifest_hash(data)
    validated = _validated_manifest(data)
    path.write_text(json.dumps(validated, indent=2) + "\n", encoding="utf-8")
    return validated["manifest_hash"]


def wilson_interval(k: int, n: int, z: float = 1.96) -> tuple[float, float] | None:
    """Wilson score interval for a binomial proportion (small-N honest)."""
    if n == 0:
        return None
    p = k / n
    denom = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    half = z * sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    return (round(max(0.0, centre - half), 4), round(min(1.0, centre + half), 4))


def _score(findings: list, conditions: list[dict]) -> dict:
    """Score labelled conditions against findings; controls are negatives."""
    payloads = [
        json.dumps(finding.to_dict(), sort_keys=True, default=str)
        for finding in findings
    ]
    detected = {
        c["id"]: any(
            all(tok in payload for tok in c["tokens"]) for payload in payloads
        )
        for c in conditions
    }
    anomalies = [c for c in conditions if c["expected"] == "anomaly"]
    controls = [c for c in conditions if c["expected"] == "control"]
    tp = sum(detected[c["id"]] for c in anomalies)
    fp = sum(detected[c["id"]] for c in controls)
    fn = len(anomalies) - tp
    tn = len(controls) - fp
    precision = tp / (tp + fp) if (tp + fp) else None
    recall = tp / len(anomalies) if anomalies else None
    specificity = tn / len(controls) if controls else None
    return {
        "positive_conditions": len(anomalies),
        "control_conditions": len(controls),
        "true_positive": tp,
        "false_negative": fn,
        "false_positive": fp,
        "true_negative": tn,
        "precision": None if precision is None else round(precision, 4),
        "recall": None if recall is None else round(recall, 4),
        "specificity": None if specificity is None else round(specificity, 4),
        "precision_ci95": wilson_interval(tp, tp + fp),
        "recall_ci95": wilson_interval(tp, len(anomalies)),
        "specificity_ci95": wilson_interval(tn, len(controls)),
        "false_positive_patterns": [
            c.get("pattern", c["id"]) for c in controls if detected[c["id"]]
        ],
        "missed_patterns": [
            c.get("pattern", c["id"]) for c in anomalies if not detected[c["id"]]
        ],
        "detected": detected,
    }


def _run_detectors(tables: dict) -> tuple[dict[str, list], list, float]:
    """Run every detector blind (the manifest is never passed in here)."""
    start = perf_counter()
    existing = _existing(tables)[0]
    components, _meta = _structural_components(tables)
    runtime = perf_counter() - start
    by_mechanism = {"existing": existing, **components}
    combined = [f for group in by_mechanism.values() for f in group]
    return by_mechanism, combined, runtime


def run_independent_validation(
    tables: dict, manifest: dict, detector_author: str, root: Path | None = None
) -> dict:
    """Freeze the detector, run blind, score, and gate any accuracy claim."""
    manifest = _validated_manifest(manifest)
    fingerprint = detector_fingerprint(root)
    by_mechanism, combined, runtime = _run_detectors(tables)
    conditions = manifest["conditions"]

    author = str(manifest.get("author", "")).strip().lower()
    blind_ack = manifest["blind_ack"]
    fingerprint_ack = manifest["detector_fingerprint_ack"]
    fingerprint_ack_valid = (
        fingerprint_ack == "BLIND"
        or fingerprint_ack.lower() == fingerprint["fingerprint"]
    )
    same_author = author == detector_author.strip().lower() or not author
    independent = (not same_author) and blind_ack and fingerprint_ack_valid

    n_anom = sum(c["expected"] == "anomaly" for c in conditions)
    n_ctrl = sum(c["expected"] == "control" for c in conditions)
    minimum_sample_met = n_anom >= _MIN_ANOMALIES and n_ctrl >= _MIN_CONTROLS
    accuracy_claim_allowed = independent and minimum_sample_met

    if not independent:
        status = (
            "NOT_INDEPENDENT_SAME_AUTHOR" if same_author
            else "NOT_INDEPENDENT_FINGERPRINT_MISMATCH" if not fingerprint_ack_valid
            else "NOT_INDEPENDENT_NO_BLIND_ACK"
        )
    elif not minimum_sample_met:
        status = "INDEPENDENT_BELOW_MINIMUM_SAMPLE"
    else:
        status = "INDEPENDENT_MINIMUM_SAMPLE_MET"

    limitations = [
        "Detection is token-substring matching within one serialized finding; "
        "it credits a condition when all its evidence tokens appear, not that "
        "the auditor accepted the finding.",
        "Author identity, organizational separation, and the blind acknowledgment "
        "are self-attested; the harness records but cannot verify them.",
        "The embedded manifest hash proves content identity only when the case "
        "designer publishes or signs that hash through an independent channel.",
        "A single engagement is not multi-entity/period/schema/currency coverage; "
        "the protocol requires replication across engagements before publishing.",
        "No confirmed-dollar or investigator-minute outcomes are measured here.",
    ]
    if not independent:
        limitations.insert(0, (
            "This run is NOT independent (an author, blind-ack, or fingerprint "
            "gate failed); metrics are development evidence only."
        ))
    elif not minimum_sample_met:
        limitations.insert(0, (
            f"Below minimum sample floor: needs >={_MIN_ANOMALIES} anomalies and "
            f">={_MIN_CONTROLS} controls; has {n_anom} and {n_ctrl}."
        ))

    return {
        "schema": REPORT_SCHEMA,
        "validation_status": status,
        "independent": independent,
        "minimum_sample_met": minimum_sample_met,
        "accuracy_claim_allowed": accuracy_claim_allowed,
        "run_at": datetime.now(timezone.utc).isoformat(),
        "runtime_seconds": round(runtime, 3),
        "detector_author": detector_author,
        "detector_fingerprint": fingerprint,
        "manifest": {
            "author": manifest.get("author"),
            "authored_at": manifest.get("authored_at"),
            "engagement": manifest.get("engagement"),
            "manifest_hash": manifest.get("manifest_hash"),
            "blind_ack": blind_ack,
            "detector_fingerprint_ack": fingerprint_ack,
            "detector_fingerprint_ack_valid": fingerprint_ack_valid,
            "conditions": len(conditions),
            "anomalies": n_anom,
            "controls": n_ctrl,
        },
        "scores": {
            "combined": _score(combined, conditions),
            "by_mechanism": {
                name: _score(findings, conditions)
                for name, findings in by_mechanism.items()
            },
        },
        "limitations": limitations,
    }


def write_report(report: dict, path: str | Path) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(report, indent=2, default=str), encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Run the Priority 7 independent-validation harness."
    )
    parser.add_argument(
        "--acl",
        default=(
            "data/external/audit/acl_sample/extracted/"
            "ACL_Rockwood/ACL_Rockwood.ACL"
        ),
        help="engagement to validate (ACL format)",
    )
    parser.add_argument(
        "--manifest",
        help="externally authored, sealed label manifest (JSON)",
    )
    parser.add_argument(
        "--seal-manifest", metavar="PATH",
        help="case designer only: compute and write the completed manifest hash",
    )
    parser.add_argument(
        "--detector-author",
        help="name/org that authored the detectors (for the independence gate)",
    )
    parser.add_argument("--out", default="state/independent_validation_report.json")
    args = parser.parse_args(argv)

    if args.seal_manifest:
        print(seal_manifest(args.seal_manifest))
        return 0
    if not args.manifest or not args.detector_author:
        parser.error("--manifest and --detector-author are required for a validation run")

    from noesis.audit.rockwood import read_tables

    tables = read_tables(args.acl)
    manifest = load_external_manifest(args.manifest)
    report = run_independent_validation(tables, manifest, args.detector_author)
    write_report(report, args.out)
    print(json.dumps({
        "validation_status": report["validation_status"],
        "independent": report["independent"],
        "accuracy_claim_allowed": report["accuracy_claim_allowed"],
        "detector_fingerprint": report["detector_fingerprint"]["fingerprint"][:16],
        "manifest_hash": (report["manifest"]["manifest_hash"] or "")[:16],
        "combined": {
            k: report["scores"]["combined"][k]
            for k in ("recall", "recall_ci95", "specificity", "specificity_ci95")
        },
        "out": args.out,
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
