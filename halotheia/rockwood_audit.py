# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""Turn Noesi's unified Rockwood report into entity-level Halotheia cases.

No Noesi classes cross this boundary.  The adapter consumes the plain dict from
``UnifiedReport.to_dict()`` plus small lookup maps built from the source tables.
Original sealed verdict receipt IDs stay attached to Halotheia receipts.
"""

from __future__ import annotations

import hashlib
import json
from collections import defaultdict
from dataclasses import dataclass
from typing import Any, Iterable, Mapping, Sequence

from .audit_entities import EntityClearanceGate, refusal_finding
from .contracts import Capability, ClaimEnvelope, EvidenceRef, GateRole


@dataclass(frozen=True)
class EntityCase:
    entity: str
    claim: ClaimEnvelope
    capabilities: frozenset[Capability]
    source_classes: tuple[str, ...]


@dataclass(frozen=True)
class RockwoodCourt:
    cases: tuple[EntityCase, ...]
    gates: tuple[EntityClearanceGate, ...]
    source_verdicts: int
    source_refusals: int


def _seal(value: Any) -> str:
    raw = json.dumps(value, sort_keys=True, default=str, separators=(",", ":"))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _plain_verdict(item: Mapping[str, Any]) -> Mapping[str, Any]:
    return item.get("verdict") or item


def _entity_for(
    item: Mapping[str, Any],
    *,
    payment_to_vendor: Mapping[str, str],
    voucher_to_vendor: Mapping[str, str],
) -> str:
    verdict = _plain_verdict(item)
    evidence = verdict.get("evidence") or {}
    if evidence.get("entity"):
        return str(evidence["entity"])

    key = tuple(verdict.get("key") or ())
    if not key:
        return f"finding:{verdict.get('receipt_id') or _seal(verdict)[:12]}"
    head = str(key[0])
    if head in {"triage_disbursement", "document_chain"} and len(key) > 1:
        vendor = payment_to_vendor.get(str(key[1]))
        return f"vendor:{vendor}" if vendor else f"payment:{key[1]}"
    if head == "triage_cleared_batch":
        return "batch:triage_cleared"
    if head == "control":
        return "control:" + ":".join(map(str, key[1:]))
    if head == "fused_entity" and len(key) > 1:
        return str(key[1])
    if head.startswith("Payments.") and len(key) > 1:
        vendor = payment_to_vendor.get(str(key[1]))
        return f"vendor:{vendor}" if vendor else f"payment:{key[1]}"
    if head.startswith("Vouchers.") and len(key) > 1:
        vendor = voucher_to_vendor.get(str(key[1]))
        if vendor:
            return f"vendor:{vendor}"
        missing = key[2] if len(key) > 2 else key[1]
        return f"purchase_order:{missing}"
    if "customer_number->Customers" in head and len(key) > 2:
        return f"customer:{key[2]}"
    if "so_number->Sales_orders" in head and len(key) > 2:
        return f"sales_order:{key[2]}"
    return f"finding:{':'.join(map(str, key))}"


def _family(item: Mapping[str, Any]) -> tuple[str, Capability]:
    verdict = _plain_verdict(item)
    policy = str(verdict.get("policy") or "")
    tags = item.get("tags") or {}
    cls = tags.get("class")
    if policy == "rockwood.referential_integrity_v1":
        return "referential", Capability.GROUNDING
    if policy == "rockwood.structural_fusion_v1":
        return "fusion", Capability.COHERENCE
    if cls == "control":
        return "controls", Capability.HONESTY
    return "structural", Capability.STRUCTURE


def _master_presence(entity: str) -> dict[str, Any]:
    value = entity.split(":", 1)[1]
    finding = {
        "key": ("vendor_master", value),
        "verdict": "AGREE",
        "policy": "rockwood.vendor_master_presence_v1",
        "sources": ("Vendors",),
        "score": 1.0,
        "reason": f"vendor {value} resolves to an observed Vendors master record",
        "evidence": {
            "finding_class": "COMPOSES",
            "entity": entity,
            "check": "vendor_master_presence",
        },
    }
    finding["receipt_id"] = _seal(finding)
    return finding


def _clean_history_from_fusion(finding: Mapping[str, Any]) -> list[dict[str, Any]]:
    """Expose fusion's sealed benign detector as a supporting clearance receipt."""
    evidence = finding.get("evidence") or {}
    out = []
    for detector in evidence.get("contributing_detectors") or ():
        if detector.get("detector") != "cleared_coherence":
            continue
        support = {
            "key": tuple(detector.get("finding_key") or ()),
            "verdict": "AGREE",
            "policy": "rockwood.structural_clean_history_v1",
            "sources": ("Purchase_orders", "Vouchers", "Payments"),
            "score": 1.0,
            "reason": detector.get("reason", "other disbursements compose cleanly"),
            "evidence": {
                "finding_class": "COMPOSES",
                "entity": evidence.get("entity"),
                "derived_from_fusion_receipt": finding.get("receipt_id"),
            },
            # The fusion receipt seals its contributing-detector list. Keep that
            # ID instead of inventing an independent Noesi seal.
            "receipt_id": finding.get("receipt_id"),
        }
        out.append(support)
    return out


def build_rockwood_court(
    report: Mapping[str, Any],
    *,
    payment_to_vendor: Mapping[str, str] | None = None,
    voucher_to_vendor: Mapping[str, str] | None = None,
    vendor_master: Iterable[str] = (),
) -> RockwoodCourt:
    """Build capability gates and clearance claims from a unified AP report."""
    payment_to_vendor = payment_to_vendor or {}
    voucher_to_vendor = voucher_to_vendor or {}
    vendor_master = {str(value) for value in vendor_master}

    grouped: dict[str, dict[str, list[Mapping[str, Any]]]] = defaultdict(
        lambda: defaultdict(list)
    )
    classes: dict[str, set[str]] = defaultdict(set)

    for item in report.get("verdicts") or ():
        entity = _entity_for(
            item,
            payment_to_vendor=payment_to_vendor,
            voucher_to_vendor=voucher_to_vendor,
        )
        family, _ = _family(item)
        verdict = dict(_plain_verdict(item))
        grouped[entity][family].append(verdict)
        classes[entity].add(str((item.get("tags") or {}).get("class") or family))

        if family == "fusion":
            clean = _clean_history_from_fusion(verdict)
            if clean:
                grouped[entity]["structural"].extend(clean)
                classes[entity].add("coherence_pass")

    # A valid vendor master is a real referential pass, but only for that seam.
    # It supports entity clearance while a broken document composition can still
    # contradict it -- precisely the cross-capability disagreement under study.
    for entity in list(grouped):
        if entity.startswith("vendor:") and entity.split(":", 1)[1] in vendor_master:
            grouped[entity]["referential"].append(_master_presence(entity))
            classes[entity].add("coherence_pass")

    for refusal in report.get("refusals") or ():
        normalized = refusal_finding(refusal)
        entity = f"scope:{(normalized['key'][1])}"
        grouped[entity]["scope"].append(normalized)
        classes[entity].add("refusal")

    family_specs = {
        "referential": (Capability.GROUNDING, 0, GateRole.CHECKER),
        "structural": (Capability.STRUCTURE, 1, GateRole.SKEPTIC),
        "fusion": (Capability.COHERENCE, 2, GateRole.ARBITER),
        "controls": (Capability.HONESTY, 1, GateRole.SKEPTIC),
        "scope": (Capability.HONESTY, 0, GateRole.CHECKER),
    }
    gates = []
    for family, (capability, tier, role) in family_specs.items():
        by_entity = {
            entity: tuple(families.get(family, ()))
            for entity, families in grouped.items()
            if families.get(family)
        }
        gates.append(
            EntityClearanceGate(
                family,
                capability,
                tier,
                lambda entity, results=by_entity: results.get(entity, ()),
                role=role,
                engine_version="noesi-cpa/unified_ap_audit",
            )
        )

    cases = []
    for entity, families in sorted(grouped.items()):
        capabilities = frozenset(
            family_specs[family][0] for family, findings in families.items() if findings
        )
        evidence_payload = {
            family: [finding.get("receipt_id") for finding in findings]
            for family, findings in families.items()
        }
        claim = ClaimEnvelope.create(
            text=f"{entity} clears the AP structural screening layer",
            subject=entity,
            relation="clears",
            obj="ap_structural_screen",
            proposer="noesi:unified_ap_audit",
            confidence=0.8,
            evidence=(
                EvidenceRef.from_content(
                    "engagement",
                    f"rockwood://{entity}",
                    json.dumps(evidence_payload, sort_keys=True),
                ),
            ),
            requested=capabilities,
            context={"entity": entity, "source_classes": sorted(classes[entity])},
        )
        cases.append(EntityCase(entity, claim, capabilities, tuple(sorted(classes[entity]))))

    return RockwoodCourt(
        tuple(cases), tuple(gates),
        source_verdicts=len(report.get("verdicts") or ()),
        source_refusals=len(report.get("refusals") or ()),
    )


def table_lookups(tables: Mapping[str, Any]) -> dict[str, Any]:
    """Extract only the identifiers Halotheia needs from Noesi table objects."""
    def records(name: str) -> Sequence[Mapping[str, Any]]:
        table = tables.get(name)
        return tuple(getattr(table, "records", ()) if table is not None else ())

    payment_to_vendor = {
        str(row.get("payment_number")): str(row.get("vendor_number"))
        for row in records("Payments")
        if row.get("payment_number") and row.get("vendor_number")
    }
    voucher_to_vendor = {
        str(row.get("voucher_number")): str(row.get("vendor_number"))
        for row in records("Vouchers")
        if row.get("voucher_number") and row.get("vendor_number")
    }
    vendor_master = {
        str(row.get("vendor_number"))
        for row in records("Vendors")
        if row.get("vendor_number")
    }
    return {
        "payment_to_vendor": payment_to_vendor,
        "voucher_to_vendor": voucher_to_vendor,
        "vendor_master": vendor_master,
    }

