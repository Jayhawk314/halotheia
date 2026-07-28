# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""Validate an independently authored field-engagement intake manifest.

This boundary deliberately refuses repository-authored demo data as field evidence.
It verifies declared file hashes, canonical roles, periods and authorship, then runs
the same canonical ingestion used by the engagement UI.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from noesis.audit.engagement_ingest import ROLE_SCHEMAS, ingest_engagement


MANIFEST_VERSION = "noesis-field-engagement-v1"


def validate_manifest(path: str | Path) -> dict:
    manifest_path = Path(path).resolve()
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError) as exc:
        raise ValueError("field manifest must be readable JSON") from exc
    if manifest.get("manifest_version") != MANIFEST_VERSION:
        raise ValueError(f"manifest_version must be {MANIFEST_VERSION}")
    engagement = manifest.get("engagement") or {}
    if not str(engagement.get("company") or "").strip() or not str(
            engagement.get("fye") or "").strip():
        raise ValueError("engagement company and fye are required")
    authorship = manifest.get("authorship") or {}
    if authorship.get("external_to_noesi") is not True:
        raise ValueError("field evidence must be declared external_to_noesi")
    if not str(authorship.get("prepared_by") or "").strip() or not str(
            authorship.get("organization") or "").strip():
        raise ValueError("external preparer and organization are required")
    declaration = str(authorship.get("declaration") or "").strip()
    if len(declaration) < 20:
        raise ValueError("authorship declaration is required")
    entries = manifest.get("files")
    if not isinstance(entries, list) or not entries:
        raise ValueError("at least one source file is required")
    role_paths = {}
    verified = []
    seen_roles = set()
    for entry in entries:
        if not isinstance(entry, dict):
            raise ValueError("each source file entry must be an object")
        role = entry.get("role")
        if role not in ROLE_SCHEMAS:
            raise ValueError(f"unknown canonical role {role!r}")
        if role in seen_roles:
            raise ValueError(f"duplicate role {role!r}; combine or version it explicitly")
        seen_roles.add(role)
        supplied = Path(str(entry.get("path") or ""))
        source = (manifest_path.parent / supplied).resolve() if not supplied.is_absolute() \
            else supplied.resolve()
        if not source.is_file():
            raise ValueError(f"source file does not exist for {role}: {supplied}")
        digest = hashlib.sha256(source.read_bytes()).hexdigest()
        claimed = str(entry.get("sha256") or "").lower()
        if digest != claimed:
            raise ValueError(f"sha256 mismatch for {role}")
        for required in ("source_system", "extraction_method", "period_start", "period_end"):
            if not str(entry.get(required) or "").strip():
                raise ValueError(f"{required} is required for {role}")
        role_paths[role] = str(source)
        verified.append({**entry, "path": str(source), "sha256_verified": True})
    ingested = ingest_engagement(
        role_paths, company=str(engagement["company"]), fye=str(engagement["fye"]))
    return {
        "ok": True, "manifest_version": MANIFEST_VERSION,
        "manifest_path": str(manifest_path), "engagement": engagement,
        "authorship": authorship, "verified_files": verified,
        "ingestion_manifest": ingested.manifest(), "engagement_object": ingested,
    }


def serializable_result(result: dict) -> dict:
    return {key: value for key, value in result.items() if key != "engagement_object"}


# ── Draft manifest helper ───────────────────────────────────────────────────
# Computes only what the file bytes can prove (hash, rows, headers, a role
# guess).  Authorship, source system, extraction method, period and control
# totals are claims about how the evidence was obtained — the external preparer
# must supply them, so the draft leaves them blank and is deliberately invalid
# until a human completes it (external_to_noesi starts false).

_DRAFT_INSTRUCTIONS = [
    "This is a DRAFT: it will be REFUSED by the validator until completed.",
    "Confirm every 'role' guess against the actual export; fix any 'REPLACE_WITH_ROLE'.",
    "Fill engagement.company and engagement.fye.",
    "Fill authorship.prepared_by/organization/declaration, then set "
    "external_to_noesi to true ONLY if the files were genuinely produced "
    "outside the noesi repository and its demo/synthetic generators.",
    "Per file, state source_system, extraction_method, period_start and "
    "period_end from the extraction itself, and take control_total from the "
    "SOURCE system (do not sum the CSV — that would be circular).",
    "Do not edit the data files after this point; the sha256 values are bound "
    "to the current bytes.",
    "Keys starting with _draft are informational and may be deleted.",
]


def _guess_role(filename: str, headers: list[str]) -> tuple[str, str]:
    """Best-effort role guess from headers + filename. Returns (role, rationale)."""
    from noesis.audit.engagement_ingest import _REQUIRED, _norm

    normed = {_norm(h) for h in headers if h}
    fname = _norm(filename)
    scores: dict[str, int] = {}
    for role, schema in ROLE_SCHEMAS.items():
        required = _REQUIRED.get(role, ())
        matched = {field for field, aliases in schema.items()
                   if any(_norm(a) in normed for a in aliases)}
        if any(field not in matched for field in required):
            continue
        name_hint = 2 if _norm(role).rstrip("s") in fname else 0
        scores[role] = len(matched) + name_hint
    if not scores:
        return "REPLACE_WITH_ROLE", "no canonical role matched the headers"
    best = max(scores.values())
    winners = sorted(role for role, s in scores.items() if s == best)
    if len(winners) > 1:
        return ("REPLACE_WITH_ROLE",
                f"ambiguous between {', '.join(winners)} — choose one")
    return winners[0], f"matched {best} field(s)/name hints for {winners[0]}"


def draft_manifest(source: str | Path) -> dict:
    """Draft a field-engagement manifest from a folder of CSVs (or one CSV)."""
    import csv

    root = Path(source).resolve()
    if root.is_dir():
        files = sorted(p for p in root.iterdir()
                       if p.is_file() and p.suffix.lower() == ".csv")
        base = root
    elif root.is_file():
        files, base = [root], root.parent
    else:
        raise ValueError(f"draft source does not exist: {source}")
    if not files:
        raise ValueError(f"no .csv files found in {source}")
    entries = []
    for path in files:
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        with path.open(encoding="utf-8-sig", newline="") as handle:
            reader = csv.reader(handle)
            headers = next(reader, [])
            rows = sum(1 for _ in reader)
        role, rationale = _guess_role(path.name, headers)
        entries.append({
            "role": role,
            "path": str(path.relative_to(base)),
            "sha256": digest,
            "source_system": "",
            "extraction_method": "",
            "period_start": "",
            "period_end": "",
            "control_total": None,
            "_draft_role_rationale": rationale,
            "_draft_rows_observed": rows,
            "_draft_headers": headers,
        })
    return {
        "manifest_version": MANIFEST_VERSION,
        "_draft_instructions": _DRAFT_INSTRUCTIONS,
        "engagement": {"company": "", "fye": "", "currency": "USD"},
        "authorship": {
            "external_to_noesi": False,
            "prepared_by": "",
            "organization": "",
            "declaration": "",
        },
        "files": entries,
    }


def main(argv: list[str] | None = None) -> int:
    import argparse
    parser = argparse.ArgumentParser(
        prog="python -m noesis.audit.field_intake",
        description="validate an independently authored field-engagement manifest, "
                    "or draft one from a folder of CSVs (--draft)")
    parser.add_argument("manifest", nargs="?",
                        help="completed manifest JSON to validate")
    parser.add_argument("--draft", metavar="FOLDER",
                        help="draft a manifest from this folder of CSV exports "
                             "(computes hashes/rows/role guesses; the external "
                             "preparer must complete authorship and extraction)")
    parser.add_argument("--out")
    args = parser.parse_args(argv)
    if bool(args.manifest) == bool(args.draft):
        parser.error("supply exactly one of: a manifest to validate, or --draft FOLDER")
    if args.draft:
        result = draft_manifest(args.draft)
    else:
        result = serializable_result(validate_manifest(args.manifest))
    encoded = json.dumps(result, ensure_ascii=False, indent=2)
    if args.out:
        Path(args.out).write_text(encoded, encoding="utf-8")
    print(encoded)  # noqa: T201
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
