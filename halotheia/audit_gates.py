# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""Adapters that wrap audit engines (e.g. noesi-cpa) as halotheia gates.

These gates never import noesi. Engine callables and plain-dict findings are
injected, mirroring ``law_gates`` and ``AletheiaAuditSink``. A finding is one
``noesis.seam.verdict.SeamVerdict`` rendered as a dict (``verdict``, ``policy``,
``sources``, ``score``, ``reason``, ``evidence`` with an optional ``kind`` and
``finding_class``, and a content-addressed ``receipt_id``).

Claim contract (finding-adjudication framing): a ``ClaimEnvelope`` asserts that
one keyed finding is a *reportable exception*. ``context["key"]`` holds the
finding key (a list/tuple); an engine gate is handed a ``run(key)`` callable
returning that engine's verdicts for the key.

The stance mapping preserves noesi's conservatism: only an engine that *proved*
a contradiction (CLASH) supports the exception; anomalies, tensions, and risk
signals are review, never a reported finding; an engine that shows the item
*reconciles* (AGREE) contradicts the exception and dismisses it; an honest
refusal is a scope limitation, never silence. The court's ACCEPT / QUARANTINE /
REJECT therefore reproduce noesi's workpaper / research-queue / dismissed
tri-partition.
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
EngineRun = Callable[[tuple], Sequence[Finding]]

# SeamVerdict name -> (stance on the "this is a reportable exception" claim,
#                      receipt status, native verdict label, confidence)
_VERDICT_MAP: dict[str, tuple[Stance, ReceiptStatus, str, float]] = {
    "CLASH": (Stance.SUPPORT, ReceiptStatus.RAN, "proved_exception", 0.9),
    "ORPHAN": (Stance.UNRESOLVED, ReceiptStatus.RAN, "structural_anomaly", 0.4),
    "TENSION": (Stance.UNRESOLVED, ReceiptStatus.RAN, "tension", 0.3),
    "AMBIGUOUS": (Stance.UNRESOLVED, ReceiptStatus.DEGRADED, "ambiguous", 0.0),
    "AGREE": (Stance.CONTRADICT, ReceiptStatus.RAN, "reconciles", 0.9),
    "ERROR": (Stance.UNRESOLVED, ReceiptStatus.ERROR, "engine_error", 0.0),
}

_REFUSAL = (Stance.UNRESOLVED, ReceiptStatus.SKIPPED, "scope_limitation", 0.0)
_UNKNOWN = (Stance.UNRESOLVED, ReceiptStatus.DEGRADED, "unknown_verdict", 0.0)


def map_seam_verdict(finding: Finding) -> tuple[Stance, ReceiptStatus, str, float]:
    """Fold one SeamVerdict dict onto (stance, status, native_verdict, confidence).

    An honest REFUSAL (``evidence.finding_class == 'REFUSAL'``) overrides the
    verdict name: a check the data could not support is a scope limitation, not
    a resolution.
    """
    evidence = finding.get("evidence") or {}
    if evidence.get("finding_class") == "REFUSAL":
        return _REFUSAL
    return _VERDICT_MAP.get(finding.get("verdict"), _UNKNOWN)


def _witness(finding: Finding) -> dict[str, Any]:
    evidence = finding.get("evidence") or {}
    return {
        "receipt_id": finding.get("receipt_id"),
        "policy": finding.get("policy"),
        "sources": list(finding.get("sources") or ()),
        "score": finding.get("score"),
        "reason": finding.get("reason", ""),
        "kind": evidence.get("kind"),
        "finding_class": evidence.get("finding_class"),
    }


class SeamVerdictGate:
    """Wrap one audit engine as a gate over a single capability.

    ``run(key)`` returns the engine's verdict dicts for the claim's finding key.
    ``kinds`` optionally restricts this gate to verdicts whose ``evidence.kind``
    is in the set (so one engine's mixed output can be presented as several
    capability-typed gates, e.g. substantive recompute vs. analytical risk). A
    key for which the engine says nothing yields a SKIPPED ``no_finding``
    receipt, so the trail shows the engine was consulted.
    """

    def __init__(
        self,
        name: str,
        capability: Capability,
        cost_tier: int,
        run: EngineRun,
        *,
        kinds: frozenset[str] | set[str] | None = None,
        role: GateRole = GateRole.CHECKER,
        engine_version: str = "unknown",
    ) -> None:
        self.name = name
        self.capabilities = frozenset({capability})
        self._capability = capability
        self.cost_tier = cost_tier
        self.role = role
        self._run = run
        self._kinds = frozenset(kinds) if kinds is not None else None
        self.engine_version = engine_version

    def _receipt(self, claim, status, stance, native_verdict, confidence, witness, duration):
        return EngineReceipt.create(
            claim=claim,
            engine=self.name,
            engine_version=self.engine_version,
            capability=self._capability,
            role=self.role,
            status=status,
            stance=stance,
            native_verdict=native_verdict,
            confidence=confidence,
            witness=witness,
            detail=(witness or {}).get("reason", "") if witness else "",
            duration_ms=duration,
        )

    def evaluate(self, claim: ClaimEnvelope) -> Sequence[EngineReceipt]:
        started = time.perf_counter()
        key = tuple(claim.context.get("key") or ())
        findings = [
            finding for finding in self._run(key)
            if self._kinds is None or (finding.get("evidence") or {}).get("kind") in self._kinds
        ]
        duration = (time.perf_counter() - started) * 1000
        if not findings:
            return [self._receipt(
                claim, ReceiptStatus.SKIPPED, Stance.UNRESOLVED, "no_finding", 0.0,
                {"key": list(key)}, duration)]
        return [
            self._receipt(claim, status, stance, native_verdict, confidence, _witness(finding), duration)
            for finding in findings
            for stance, status, native_verdict, confidence in (map_seam_verdict(finding),)
        ]
