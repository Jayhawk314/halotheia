# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""Human-in-the-loop audit workflow state and completion readiness.

Detectors produce evidence; auditors assess risks, controls, scope limitations,
and whether the engagement is ready for a reporting decision.  This module keeps
those judgments separate from detector receipts while making them durable and
tamper-evident through the shared decision trail.

The workflow deliberately fails closed.  A low SAD total is not a completion
conclusion while candidate misstatements, risk signals, control observations,
scope items, or completion procedures remain unresolved.
"""

from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re

from noesis.audit import trail


SCHEMA_VERSION = "noesis-audit-workflow-v1"

RISK_LEVELS = ("unassessed", "low", "moderate", "high", "significant")
CONTROL_RESULTS = ("unassessed", "effective", "deficient", "not_applicable")
IMPLEMENTATION_RESULTS = (
    "unassessed", "implemented", "not_implemented", "not_applicable",
)
OPERATING_RESULTS = ("not_tested", "effective", "ineffective", "not_applicable")
SCOPE_RESULTS = ("unresolved", "resolved", "scope_limitation")
STAGE_RESULTS = ("not_started", "in_progress", "complete")
EVIDENCE_REQUEST_RESULTS = (
    "open", "requested", "received", "validated", "rejected", "superseded",
)
EVIDENCE_REVIEW_RESULTS = ("not_reviewed", "approved", "changes_requested")
DATA_REVIEW_RESULTS = ("pending", "approved", "changes_requested", "not_applicable")

COMPLETION_CHECKS = (
    "final_analytical_review",
    "subsequent_events",
    "going_concern",
    "management_representations",
    "evidence_sufficiency",
    "engagement_review",
)


def engagement_id(report: dict) -> str:
    """Stable identity for one company/period, safe as a JSON mapping key."""
    company = str(report.get("company") or "engagement").strip()
    fye = str(report.get("fye") or "undated").strip()
    return f"{company}|{fye}"


def scope_id(item: dict) -> str:
    """Stable identity for a refusal/scope item without mutating the item."""
    payload = json.dumps(item, sort_keys=True, separators=(",", ":"),
                         ensure_ascii=False, default=str).encode("utf-8")
    return "scope|" + hashlib.sha256(payload).hexdigest()[:20]


def _blank(report: dict) -> dict:
    return {
        "company": report.get("company", "engagement"),
        "fye": report.get("fye", ""),
        "materiality": {"amount": 0.0, "basis": "", "rationale": ""},
        "stages": {
            "risk_assessment": {"status": "not_started", "note": ""},
            "controls": {"status": "not_started", "note": ""},
        },
        "risks": {},
        "controls": {},
        "procedures": {},
        "procedure_runs": {},
        "procedure_run_history": {},
        "procedure_run_reviews": {},
        "rerun_requests": {},
        "evidence_requests": {},
        "team": {"preparer": "", "reviewer": "", "engagement_partner": ""},
        "data_approvals": {},
        "workpaper_lock": {"status": "unlocked"},
        "lock_history": [],
        "scope": {},
        "completion": {
            name: {"done": False, "note": "", "evidence": []}
            for name in COMPLETION_CHECKS
        },
    }


def load(path: str | Path) -> dict:
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError):
        return {"schema_version": SCHEMA_VERSION, "engagements": {}}
    if data.get("schema_version") != SCHEMA_VERSION:
        return {"schema_version": SCHEMA_VERSION, "engagements": {}}
    if not isinstance(data.get("engagements"), dict):
        data["engagements"] = {}
    return data


def save(path: str | Path, state: dict) -> None:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")


def get_engagement(state: dict, report: dict) -> dict:
    eid = engagement_id(report)
    engagement = state.setdefault("engagements", {}).setdefault(eid, _blank(report))
    # Forward-fill fields when an older v1 state lacks a newly added key.
    blank = _blank(report)
    for key, value in blank.items():
        engagement.setdefault(key, value)
    for key, value in blank["stages"].items():
        engagement["stages"].setdefault(key, value)
    for key, value in blank["completion"].items():
        engagement["completion"].setdefault(key, value)
    # v1 initially stored completion as bare booleans. Preserve the decision but
    # require a note/evidence reference before readiness can rely on it.
    for key in COMPLETION_CHECKS:
        current = engagement["completion"].get(key)
        if isinstance(current, bool):
            engagement["completion"][key] = {
                "done": current, "note": "", "evidence": [],
            }
        elif not isinstance(current, dict):
            engagement["completion"][key] = {
                "done": False, "note": "", "evidence": [],
            }
    return engagement


def _clean_note(value) -> str:
    return str(value or "").strip()[:4000]


def _clean_bool(value) -> bool:
    if not isinstance(value, bool):
        raise ValueError("expected a JSON boolean")
    return value


def _clean_short(value, limit: int = 500) -> str:
    return str(value or "").strip()[:limit]


def _clean_evidence(value) -> list[dict]:
    if value is None:
        return []
    if not isinstance(value, list):
        raise ValueError("evidence must be a list")
    cleaned = []
    for item in value[:50]:
        if not isinstance(item, dict):
            raise ValueError("each evidence reference must be an object")
        digest = str(item.get("sha256") or "").lower()
        if not re.fullmatch(r"[0-9a-f]{64}", digest):
            raise ValueError("evidence sha256 must be 64 hexadecimal characters")
        try:
            size = int(item.get("size") or 0)
        except (TypeError, ValueError) as exc:
            raise ValueError("evidence size must be an integer") from exc
        if size < 0:
            raise ValueError("evidence size cannot be negative")
        cleaned.append({
            "name": _clean_short(item.get("name"), 512) or "evidence",
            "size": size,
            "sha256": digest,
            "media_type": _clean_short(item.get("media_type"), 200),
            "stored_path": _clean_short(item.get("stored_path"), 1000),
            "uploaded_at": _clean_short(item.get("uploaded_at"), 100),
        })
    return cleaned


def _clean_ids(value, *, limit: int = 100) -> list[str]:
    if value is None:
        return []
    if not isinstance(value, list):
        raise ValueError("procedure_ids must be a list")
    return list(dict.fromkeys(_clean_short(item, 300) for item in value[:limit]
                              if _clean_short(item, 300)))


def apply_update(engagement: dict, section: str, key: str, values: dict) -> dict:
    """Validate and apply one auditable workflow decision."""
    if not isinstance(values, dict):
        raise ValueError("values must be an object")
    if (engagement.get("workpaper_lock", {}).get("status") == "locked"
            and section != "workpaper_lock"):
        raise ValueError("workpaper is locked; unlock it before changing engagement state")

    if section == "materiality":
        try:
            amount = float(values.get("amount", 0) or 0)
        except (TypeError, ValueError) as exc:
            raise ValueError("materiality amount must be numeric") from exc
        if amount < 0:
            raise ValueError("materiality amount cannot be negative")
        engagement["materiality"] = {
            "amount": amount,
            "basis": _clean_note(values.get("basis")),
            "rationale": _clean_note(values.get("rationale")),
        }
    elif section == "stage":
        if key not in ("risk_assessment", "controls"):
            raise ValueError("unknown workflow stage")
        status = values.get("status", "not_started")
        if status not in STAGE_RESULTS:
            raise ValueError(f"unknown stage status {status!r}")
        engagement["stages"][key] = {
            "status": status, "note": _clean_note(values.get("note")),
        }
    elif section == "risk":
        level = values.get("level", "unassessed")
        if level not in RISK_LEVELS:
            raise ValueError(f"unknown risk level {level!r}")
        current = engagement["risks"].get(key, {})
        manual = bool(values.get("manual", current.get("manual", False)))
        title = _clean_short(values.get("title", current.get("title")), 1000)
        archived = bool(values.get("archived", current.get("archived", False)))
        if manual and not archived and not title:
            raise ValueError("manual risk title is required")
        engagement["risks"][key] = {
            "level": level,
            "response": _clean_note(values.get("response")),
            "note": _clean_note(values.get("note")),
            "manual": manual,
            "title": title,
            "cycle": _clean_short(values.get("cycle", current.get("cycle")))
                     or "unassigned",
            "assertion": _clean_short(
                values.get("assertion", current.get("assertion"))) or "unspecified",
            "archived": archived,
            "procedure_ids": _clean_ids(
                values.get("procedure_ids", current.get("procedure_ids", []))),
        }
    elif section == "control":
        design = values.get("design", "unassessed")
        implementation = values.get("implementation", "unassessed")
        operating = values.get("operating_effectiveness", "not_tested")
        if design not in CONTROL_RESULTS:
            raise ValueError(f"unknown control design result {design!r}")
        if implementation not in IMPLEMENTATION_RESULTS:
            raise ValueError(f"unknown implementation result {implementation!r}")
        if operating not in OPERATING_RESULTS:
            raise ValueError(f"unknown operating result {operating!r}")
        reliance = _clean_bool(values.get("reliance", False))
        current = engagement["controls"].get(key, {})
        manual = bool(values.get("manual", current.get("manual", False)))
        title = _clean_short(values.get("title", current.get("title")), 1000)
        archived = bool(values.get("archived", current.get("archived", False)))
        if manual and not archived and not title:
            raise ValueError("manual control title is required")
        engagement["controls"][key] = {
            "design": design,
            "implementation": implementation,
            "operating_effectiveness": operating,
            "reliance": reliance,
            "note": _clean_note(values.get("note")),
            "manual": manual,
            "title": title,
            "objective": _clean_note(
                values.get("objective", current.get("objective"))),
            "cycle": _clean_short(values.get("cycle", current.get("cycle")))
                     or "unassigned",
            "assertion": _clean_short(
                values.get("assertion", current.get("assertion"))) or "authorization",
            "archived": archived,
        }
    elif section == "scope":
        status = values.get("status", "unresolved")
        if status not in SCOPE_RESULTS:
            raise ValueError(f"unknown scope result {status!r}")
        engagement["scope"][key] = {
            "status": status, "note": _clean_note(values.get("note")),
        }
    elif section == "procedure":
        engagement["procedures"][key] = {
            "selected": _clean_bool(values.get("selected")),
            "rationale": _clean_note(values.get("rationale")),
        }
    elif section == "evidence_request":
        current = engagement["evidence_requests"].get(key, {})
        status = values.get("status", current.get("status", "open"))
        review_status = values.get(
            "review_status", current.get("review_status", "not_reviewed"))
        if status not in EVIDENCE_REQUEST_RESULTS:
            raise ValueError(f"unknown evidence request status {status!r}")
        if review_status not in EVIDENCE_REVIEW_RESULTS:
            raise ValueError(f"unknown evidence review result {review_status!r}")
        evidence = _clean_evidence(values.get("evidence", current.get("evidence", [])))
        note = _clean_note(values.get("note", current.get("note")))
        validation_note = _clean_note(
            values.get("validation_note", current.get("validation_note")))
        prepared_by = _clean_short(
            values.get("prepared_by", current.get("prepared_by")), 300)
        reviewed_by = _clean_short(
            values.get("reviewed_by", current.get("reviewed_by")), 300)
        if status in ("received", "validated") and not evidence and not note:
            raise ValueError("received evidence requires an attachment or documented response")
        if status == "validated" and (not prepared_by or not validation_note):
            raise ValueError("validated evidence requires preparer and validation note")
        if review_status != "not_reviewed" and status != "validated":
            raise ValueError("only validated evidence can be reviewed")
        if review_status in ("approved", "changes_requested") and not reviewed_by:
            raise ValueError("evidence review requires reviewer identity")
        if review_status == "approved" and reviewed_by.casefold() == prepared_by.casefold():
            raise ValueError("preparer and reviewer must be different people")
        team = engagement.get("team", {})
        if team.get("preparer") and prepared_by and prepared_by != team["preparer"]:
            raise ValueError("evidence preparer must match the assigned engagement preparer")
        allowed_reviewers = {team.get("reviewer"), team.get("engagement_partner")} - {"", None}
        if allowed_reviewers and reviewed_by and reviewed_by not in allowed_reviewers:
            raise ValueError("evidence reviewer must match an assigned reviewer or partner")
        engagement["evidence_requests"][key] = {
            "status": status,
            "owner": _clean_short(values.get("owner", current.get("owner")), 300),
            "due_date": _clean_short(
                values.get("due_date", current.get("due_date")), 40),
            "note": note,
            "evidence": evidence,
            "prepared_by": prepared_by,
            "validation_note": validation_note,
            "review_status": review_status,
            "reviewed_by": reviewed_by,
            "review_note": _clean_note(
                values.get("review_note", current.get("review_note"))),
            "policy_value": _clean_short(
                values.get("policy_value", current.get("policy_value")), 300),
            "updated_at": datetime.now(timezone.utc).isoformat(),
        }
    elif section == "procedure_run":
        run = engagement["procedure_runs"].get(key)
        if not run:
            raise ValueError("unknown procedure run")
        review_status = values.get("review_status", "not_reviewed")
        if review_status not in EVIDENCE_REVIEW_RESULTS:
            raise ValueError(f"unknown procedure review result {review_status!r}")
        reviewed_by = _clean_short(values.get("reviewed_by"), 300)
        if review_status != "not_reviewed" and not reviewed_by:
            raise ValueError("procedure review requires reviewer identity")
        if review_status == "approved" and run.get("status") != "completed":
            raise ValueError("only a completed procedure run can be approved")
        allowed_reviewers = {
            engagement.get("team", {}).get("reviewer"),
            engagement.get("team", {}).get("engagement_partner"),
        } - {"", None}
        if allowed_reviewers and reviewed_by and reviewed_by not in allowed_reviewers:
            raise ValueError("procedure reviewer must match an assigned reviewer or partner")
        engagement["procedure_run_reviews"][run["run_id"]] = {
            "review_status": review_status,
            "reviewed_by": reviewed_by,
            "review_note": _clean_note(values.get("review_note")),
            "reviewed_at": datetime.now(timezone.utc).isoformat(),
        }
    elif section == "procedure_rerun":
        if key not in engagement["procedure_runs"]:
            raise ValueError("procedure has no prior run to rerun")
        requested_by = _clean_short(values.get("requested_by"), 300)
        reason = _clean_note(values.get("reason"))
        if not requested_by or not reason:
            raise ValueError("rerun requires requester identity and reason")
        current = engagement["rerun_requests"].get(key, {})
        engagement["rerun_requests"][key] = {
            "sequence": int(current.get("sequence", 0)) + 1,
            "requested_by": requested_by, "reason": reason,
            "requested_at": datetime.now(timezone.utc).isoformat(),
        }
    elif section == "team":
        team = {
            "preparer": _clean_short(values.get("preparer"), 300),
            "reviewer": _clean_short(values.get("reviewer"), 300),
            "engagement_partner": _clean_short(values.get("engagement_partner"), 300),
        }
        assigned = [value.casefold() for value in team.values() if value]
        if len(assigned) != len(set(assigned)):
            raise ValueError("engagement team roles must be assigned to different people")
        engagement["team"] = team
    elif section == "data_approval":
        extraction = values.get("extraction_result", "pending")
        transformation = values.get("transformation_result", "pending")
        if extraction not in DATA_REVIEW_RESULTS or transformation not in DATA_REVIEW_RESULTS:
            raise ValueError("unknown extraction/transformation review result")
        prepared_by = _clean_short(values.get("prepared_by"), 300)
        reviewed_by = _clean_short(values.get("reviewed_by"), 300)
        if (extraction == "approved" or transformation == "approved") and (
                not prepared_by or not reviewed_by):
            raise ValueError("data approval requires preparer and reviewer identity")
        if prepared_by and reviewed_by and prepared_by.casefold() == reviewed_by.casefold():
            raise ValueError("data preparer and reviewer must be different people")
        team = engagement.get("team", {})
        if team.get("preparer") and prepared_by != team["preparer"]:
            raise ValueError("data preparer must match the assigned engagement preparer")
        allowed_reviewers = {team.get("reviewer"), team.get("engagement_partner")} - {"", None}
        if allowed_reviewers and reviewed_by not in allowed_reviewers:
            raise ValueError("data reviewer must match an assigned reviewer or partner")
        engagement["data_approvals"][key] = {
            "extraction_result": extraction,
            "transformation_result": transformation,
            "prepared_by": prepared_by, "reviewed_by": reviewed_by,
            "extraction_note": _clean_note(values.get("extraction_note")),
            "transformation_note": _clean_note(values.get("transformation_note")),
            "approved_at": datetime.now(timezone.utc).isoformat(),
        }
    elif section == "workpaper_lock":
        action = values.get("action")
        now = datetime.now(timezone.utc).isoformat()
        current = engagement.get("workpaper_lock", {"status": "unlocked"})
        if action == "lock":
            if current.get("status") == "locked":
                raise ValueError("workpaper is already locked")
            locked_by = _clean_short(values.get("locked_by"), 300)
            reason = _clean_note(values.get("reason"))
            snapshot_hash = str(values.get("snapshot_hash") or "").lower()
            if not locked_by or not reason or not re.fullmatch(r"[0-9a-f]{64}", snapshot_hash):
                raise ValueError("lock requires identity, reason, and sealed snapshot hash")
            allowed = {engagement.get("team", {}).get("reviewer"),
                       engagement.get("team", {}).get("engagement_partner")} - {"", None}
            if allowed and locked_by not in allowed:
                raise ValueError("only an assigned reviewer or partner can lock the workpaper")
            engagement["workpaper_lock"] = {
                "status": "locked", "locked_by": locked_by, "locked_at": now,
                "reason": reason, "snapshot_hash": snapshot_hash,
                "supersedes_snapshot_hash": current.get("supersedes_snapshot_hash", ""),
            }
        elif action == "unlock":
            if current.get("status") != "locked":
                raise ValueError("workpaper is not locked")
            unlocked_by = _clean_short(values.get("unlocked_by"), 300)
            reason = _clean_note(values.get("reason"))
            if not unlocked_by or not reason:
                raise ValueError("unlock requires identity and reason")
            allowed = {engagement.get("team", {}).get("reviewer"),
                       engagement.get("team", {}).get("engagement_partner")} - {"", None}
            if allowed and unlocked_by not in allowed:
                raise ValueError("only an assigned reviewer or partner can unlock the workpaper")
            engagement["lock_history"].append({**current, "unlocked_by": unlocked_by,
                                                "unlocked_at": now,
                                                "unlock_reason": reason})
            engagement["workpaper_lock"] = {
                "status": "unlocked", "unlocked_by": unlocked_by,
                "unlocked_at": now, "unlock_reason": reason,
                "supersedes_snapshot_hash": current.get("snapshot_hash", ""),
            }
        else:
            raise ValueError("workpaper lock action must be lock or unlock")
    elif section == "completion":
        if key not in COMPLETION_CHECKS:
            raise ValueError("unknown completion procedure")
        engagement["completion"][key] = {
            "done": _clean_bool(values.get("done")),
            "note": _clean_note(values.get("note")),
            "evidence": _clean_evidence(values.get("evidence", [])),
        }
    else:
        raise ValueError(f"unknown workflow section {section!r}")

    engagement["updated_at"] = datetime.now(timezone.utc).isoformat()
    return engagement


def update(report: dict, section: str, key: str, values: dict, *,
           state_path: str | Path, trail_path: str | Path,
           actor: str = "engagement_view") -> dict:
    """Persist one decision and append the same decision to the hash chain."""
    state = load(state_path)
    engagement = get_engagement(state, report)
    if section == "evidence_request":
        request_ids = {
            item.get("request_id")
            for item in (report.get("procedure_coverage") or {}).get(
                "evidence_requests", [])
        }
        if key not in request_ids:
            raise ValueError("unknown evidence request")
    apply_update(engagement, section, key, values)
    save(state_path, state)
    trail.append(trail_path, {
        "engagement_id": engagement_id(report),
        "workflow_section": section,
        "workflow_key": key,
        "values": values,
    }, actor=actor)
    return engagement


def _finding_id(report: dict, item: dict) -> str:
    v = item["verdict"]
    key = " · ".join(str(x) for x in v.get("key", []))
    return f"{report['company']}|{v['domain']}|{key}"


def _phase_items(report: dict, phase: str) -> list[dict]:
    return [item for item in report.get("verdicts", [])
            if item.get("tags", {}).get("phase") == phase]


def readiness(report: dict, engagement: dict, sad: dict,
              trail_status: dict | None = None,
              procedure_coverage: dict | None = None,
              review_sources: list[dict] | None = None) -> dict:
    """Derive completion readiness and possible reporting implications."""
    blockers: list[dict] = []

    materiality = engagement.get("materiality", {})
    if float(materiality.get("amount") or 0) <= 0:
        blockers.append({"code": "MATERIALITY_NOT_SET", "count": 1})

    for phase in ("risk_assessment", "controls"):
        stage = engagement.get("stages", {}).get(phase, {})
        if stage.get("status") != "complete":
            blockers.append({"code": f"{phase.upper()}_NOT_COMPLETE", "count": 1})

    risk_items = _phase_items(report, "risk_assessment")
    risk_ids = [_finding_id(report, item) for item in risk_items]
    risk_ids.extend(
        fid for fid, record in engagement.get("risks", {}).items()
        if record.get("manual") and not record.get("archived") and fid not in risk_ids
    )
    unassessed_risks = []
    missing_responses = []
    missing_procedure_links = []
    have_procedure_contracts = bool(
        (report.get("procedure_coverage") or {}).get("procedures"))
    if have_procedure_contracts:
        team = engagement.get("team", {})
        missing_team = [role for role in ("preparer", "reviewer") if not team.get(role)]
        if missing_team:
            blockers.append({"code": "TEAM_ASSIGNMENTS_INCOMPLETE",
                             "count": len(missing_team), "items": missing_team})
    for fid in risk_ids:
        assessment = engagement.get("risks", {}).get(fid, {})
        level = assessment.get("level", "unassessed")
        if level == "unassessed":
            unassessed_risks.append(fid)
        if level in ("high", "significant") and not assessment.get("response"):
            missing_responses.append(fid)
        if (have_procedure_contracts and level in ("high", "significant")
                and not assessment.get("procedure_ids")):
            missing_procedure_links.append(fid)
    if unassessed_risks:
        blockers.append({"code": "RISKS_UNASSESSED", "count": len(unassessed_risks)})
    if missing_responses:
        blockers.append({"code": "HIGH_RISKS_WITHOUT_RESPONSE",
                         "count": len(missing_responses)})
    if missing_procedure_links:
        blockers.append({"code": "HIGH_RISKS_WITHOUT_PROCEDURE",
                         "count": len(missing_procedure_links)})

    control_items = _phase_items(report, "controls")
    control_ids = [_finding_id(report, item) for item in control_items]
    control_ids.extend(
        fid for fid, record in engagement.get("controls", {}).items()
        if record.get("manual") and not record.get("archived") and fid not in control_ids
    )
    unassessed_controls = []
    invalid_reliance = []
    for fid in control_ids:
        assessment = engagement.get("controls", {}).get(fid, {})
        if assessment.get("design", "unassessed") == "unassessed" or \
                assessment.get("implementation", "unassessed") == "unassessed":
            unassessed_controls.append(fid)
        if assessment.get("reliance") and (
            assessment.get("design") != "effective"
            or assessment.get("implementation") != "implemented"
            or assessment.get("operating_effectiveness") != "effective"
        ):
            invalid_reliance.append(fid)
    if unassessed_controls:
        blockers.append({"code": "CONTROLS_UNASSESSED",
                         "count": len(unassessed_controls)})
    if invalid_reliance:
        blockers.append({"code": "CONTROL_RELIANCE_UNSUPPORTED",
                         "count": len(invalid_reliance)})

    procedure_coverage = (procedure_coverage
                          if procedure_coverage is not None
                          else report.get("procedure_coverage") or {})
    selected_blocked = []
    selected_partial = []
    selected_pending_run = []
    procedure_review_pending = []
    unjustified_exclusions = []
    for procedure in procedure_coverage.get("procedures", []):
        decision = engagement.get("procedures", {}).get(
            procedure.get("procedure_id"), {})
        selected = decision.get("selected", procedure.get("selected", True))
        if not selected:
            if not decision.get("rationale"):
                unjustified_exclusions.append(procedure.get("procedure_id"))
            continue
        if procedure.get("status") == "blocked":
            selected_blocked.append(procedure.get("procedure_id"))
        elif procedure.get("status") == "partial":
            selected_partial.append(procedure.get("procedure_id"))
        elif procedure.get("execution_status") in ("ready_to_run", "not_run", "error"):
            selected_pending_run.append(procedure.get("procedure_id"))
        run = procedure.get("procedure_run")
        if (run and run.get("status") == "completed"
                and run.get("review_status") != "approved"):
            procedure_review_pending.append(procedure.get("procedure_id"))
    if selected_blocked:
        blockers.append({"code": "SELECTED_PROCEDURES_BLOCKED",
                         "count": len(selected_blocked),
                         "items": selected_blocked})
    if selected_partial:
        blockers.append({"code": "SELECTED_PROCEDURES_PARTIAL",
                         "count": len(selected_partial),
                         "items": selected_partial})
    if selected_pending_run:
        blockers.append({"code": "SELECTED_PROCEDURES_PENDING_RUN",
                         "count": len(selected_pending_run),
                         "items": selected_pending_run})
    if procedure_review_pending:
        blockers.append({"code": "PROCEDURE_RUN_REVIEW_PENDING",
                         "count": len(procedure_review_pending),
                         "items": procedure_review_pending})
    if unjustified_exclusions:
        blockers.append({"code": "PROCEDURE_EXCLUSIONS_WITHOUT_RATIONALE",
                         "count": len(unjustified_exclusions),
                         "items": unjustified_exclusions})

    evidence_review_pending = [
        item.get("request_id")
        for item in procedure_coverage.get("evidence_requests", [])
        if item.get("status") in ("received", "validated")
        and not item.get("fulfilled")
    ]
    if evidence_review_pending:
        blockers.append({"code": "EVIDENCE_REVIEW_PENDING",
                         "count": len(evidence_review_pending),
                         "items": evidence_review_pending})

    extraction_pending = []
    transformation_pending = []
    for source in review_sources or []:
        approval = source.get("current", {})
        if approval.get("extraction_result") != "approved":
            extraction_pending.append(source.get("source_id"))
        if (source.get("requires_transformation_approval")
                and approval.get("transformation_result") != "approved"):
            transformation_pending.append(source.get("source_id"))
    if extraction_pending:
        blockers.append({"code": "EXTRACTION_APPROVAL_PENDING",
                         "count": len(extraction_pending), "items": extraction_pending})
    if transformation_pending:
        blockers.append({"code": "TRANSFORMATION_APPROVAL_PENDING",
                         "count": len(transformation_pending),
                         "items": transformation_pending})

    open_misstatements = int(sad.get("open_count") or sad.get("undisposed") or 0)
    if open_misstatements:
        blockers.append({"code": "MISSTATEMENTS_UNRESOLVED", "count": open_misstatements})
    review_open = int(sad.get("review_open_count") or 0)
    if review_open:
        blockers.append({"code": "SUBSTANTIVE_ITEMS_UNRESOLVED", "count": review_open})
    if sad.get("invalid_waiver_count"):
        blockers.append({"code": "WAIVERS_ABOVE_TRIVIAL_THRESHOLD",
                         "count": sad["invalid_waiver_count"]})

    unresolved_scope = 0
    limitations = 0
    for item in report.get("refusals", []):
        decision = engagement.get("scope", {}).get(scope_id(item), {})
        status = decision.get("status", "unresolved")
        unresolved_scope += status == "unresolved"
        limitations += status == "scope_limitation"
    if unresolved_scope:
        blockers.append({"code": "SCOPE_ITEMS_UNRESOLVED", "count": unresolved_scope})

    completion = engagement.get("completion", {})
    incomplete_checks = [
        name for name in COMPLETION_CHECKS
        if not completion.get(name, {}).get("done", False)
    ]
    unsupported_checks = [
        name for name in COMPLETION_CHECKS
        if completion.get(name, {}).get("done", False)
        and not completion.get(name, {}).get("note")
        and not completion.get(name, {}).get("evidence")
    ]
    if incomplete_checks:
        blockers.append({"code": "COMPLETION_PROCEDURES_INCOMPLETE",
                         "count": len(incomplete_checks), "items": incomplete_checks})
    if unsupported_checks:
        blockers.append({"code": "COMPLETION_EVIDENCE_MISSING",
                         "count": len(unsupported_checks),
                         "items": unsupported_checks})

    if trail_status is not None and not trail_status.get("ok", False):
        blockers.append({"code": "DECISION_TRAIL_BROKEN", "count": 1})

    ready = not blockers
    if not ready:
        implication = "not_ready"
    elif limitations:
        implication = "qualified_or_disclaimer_consideration"
    elif sad.get("conclusion") == "material":
        implication = "qualified_or_adverse_consideration"
    else:
        implication = "unmodified_opinion_candidate"

    return {
        "ready": ready,
        "status": "ready_for_auditor_evaluation" if ready else "not_ready",
        "report_implication": implication,
        "blockers": blockers,
        "risk_items": len(risk_ids),
        "control_items": len(control_ids),
        "procedure_items": len(procedure_coverage.get("procedures", [])),
        "review_sources": len(review_sources or []),
        "workpaper_locked": engagement.get("workpaper_lock", {}).get("status") == "locked",
        "scope_items": len(report.get("refusals", [])),
        "scope_limitations": limitations,
        "completion_done": sum(
            1 for name in COMPLETION_CHECKS
            if completion.get(name, {}).get("done", False)),
        "completion_total": len(COMPLETION_CHECKS),
    }
