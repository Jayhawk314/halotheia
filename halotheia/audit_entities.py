# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""Capability-typed gates for entity-clearance adjudication.

Unlike :mod:`halotheia.audit_gates`, whose claim is "this is a reportable
exception", these gates judge the dual claim "this entity/batch clears the
screening layer".  Consequently AGREE supports clearance while ORPHAN and CLASH
contradict it.  TENSION remains unresolved and can never manufacture an
exception.
"""

from __future__ import annotations

import time
from typing import Any, Callable, Mapping, Sequence

from .contracts import (
    Capability,
    ClaimEnvelope,
    EngineReceipt,
    GateRole,
    ReceiptStatus,
    Stance,
)

Finding = Mapping[str, Any]
EntityRun = Callable[[str], Sequence[Finding]]


_CLEARANCE_MAP: dict[str, tuple[Stance, ReceiptStatus, str, float]] = {
    "AGREE": (Stance.SUPPORT, ReceiptStatus.RAN, "clears", 0.9),
    "ORPHAN": (Stance.CONTRADICT, ReceiptStatus.RAN, "orphan", 0.9),
    "CLASH": (Stance.CONTRADICT, ReceiptStatus.RAN, "proved_exception", 0.95),
    "TENSION": (Stance.UNRESOLVED, ReceiptStatus.RAN, "tension", 0.4),
    "AMBIGUOUS": (Stance.UNRESOLVED, ReceiptStatus.DEGRADED, "fusion_ambiguous", 0.0),
    "ERROR": (Stance.UNRESOLVED, ReceiptStatus.ERROR, "engine_error", 0.0),
    "REFUSAL": (Stance.UNRESOLVED, ReceiptStatus.SKIPPED, "scope_limitation", 0.0),
}
_UNKNOWN = (Stance.UNRESOLVED, ReceiptStatus.DEGRADED, "unknown_verdict", 0.0)


def map_clearance_verdict(finding: Finding) -> tuple[Stance, ReceiptStatus, str, float]:
    evidence = finding.get("evidence") or {}
    if evidence.get("finding_class") == "REFUSAL" or finding.get("type") == "refusal":
        return _CLEARANCE_MAP["REFUSAL"]
    return _CLEARANCE_MAP.get(str(finding.get("verdict", "")).upper(), _UNKNOWN)


def _witness(finding: Finding) -> dict[str, Any]:
    evidence = finding.get("evidence") or {}
    return {
        "receipt_id": finding.get("receipt_id"),
        "key": list(finding.get("key") or ()),
        "policy": finding.get("policy"),
        "sources": list(finding.get("sources") or ()),
        "score": finding.get("score"),
        "reason": finding.get("reason", ""),
        "finding_class": evidence.get("finding_class"),
        "entity": evidence.get("entity"),
        "conflict": evidence.get("conflict"),
        "contributing_detectors": evidence.get("contributing_detectors"),
    }


class EntityClearanceGate:
    """Run one detector family for the entity in ``claim.context['entity']``."""

    def __init__(
        self,
        name: str,
        capability: Capability,
        cost_tier: int,
        run: EntityRun,
        *,
        role: GateRole = GateRole.CHECKER,
        engine_version: str = "unknown",
    ) -> None:
        self.name = name
        self.capabilities = frozenset({capability})
        self.capability = capability
        self.cost_tier = cost_tier
        self.role = role
        self.run = run
        self.engine_version = engine_version

    def evaluate(self, claim: ClaimEnvelope) -> Sequence[EngineReceipt]:
        started = time.perf_counter()
        entity = str(claim.context.get("entity") or "")
        findings = list(self.run(entity))
        duration = (time.perf_counter() - started) * 1000
        if not findings:
            return (
                EngineReceipt.create(
                    claim=claim,
                    engine=self.name,
                    engine_version=self.engine_version,
                    capability=self.capability,
                    role=self.role,
                    status=ReceiptStatus.SKIPPED,
                    stance=Stance.UNRESOLVED,
                    native_verdict="no_finding",
                    detail=f"no {self.name} result for {entity}",
                    witness={"entity": entity},
                    duration_ms=duration,
                ),
            )

        receipts = []
        for finding in findings:
            stance, status, native, confidence = map_clearance_verdict(finding)
            witness = _witness(finding)
            receipts.append(
                EngineReceipt.create(
                    claim=claim,
                    engine=self.name,
                    engine_version=self.engine_version,
                    capability=self.capability,
                    role=self.role,
                    status=status,
                    stance=stance,
                    native_verdict=native,
                    confidence=confidence,
                    detail=witness["reason"],
                    witness=witness,
                    duration_ms=duration,
                )
            )
        return tuple(receipts)


def refusal_finding(refusal: Mapping[str, Any]) -> dict[str, Any]:
    """Normalize a unified-report refusal into the same plain finding shape."""
    procedure = refusal.get("procedure") or refusal.get("check") or "refused"
    return {
        "type": "refusal",
        "key": ("refusal", procedure),
        "verdict": "REFUSAL",
        "policy": "audit.scope",
        "sources": (),
        "score": None,
        "reason": refusal.get("reason", "procedure refused"),
        "evidence": {"finding_class": "REFUSAL", "cycle": refusal.get("cycle")},
        "receipt_id": None,
    }

