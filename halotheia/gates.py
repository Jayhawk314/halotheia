# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""Adapters over the engines already present in the workspace."""

from __future__ import annotations

import hashlib
import time
from dataclasses import dataclass
from typing import Any, Callable, Iterable, Sequence

from .contracts import (
    Capability,
    ClaimEnvelope,
    EngineReceipt,
    GateRole,
    ReceiptStatus,
    Stance,
)


@dataclass(frozen=True)
class GateObservation:
    stance: Stance
    native_verdict: str
    confidence: float = 0.0
    status: ReceiptStatus = ReceiptStatus.RAN
    witness: Any = None
    detail: str = ""
    assumptions: tuple[str, ...] = ()


class CallableGate:
    def __init__(
        self,
        name: str,
        capability: Capability,
        function: Callable[[ClaimEnvelope], GateObservation],
        *,
        role: GateRole = GateRole.CHECKER,
        cost_tier: int = 1,
        version: str = "unknown",
    ) -> None:
        self.name = name
        self.capabilities = frozenset({capability})
        self.capability = capability
        self.function = function
        self.role = role
        self.cost_tier = cost_tier
        self.version = version

    def evaluate(self, claim: ClaimEnvelope) -> Sequence[EngineReceipt]:
        started = time.perf_counter()
        observation = self.function(claim)
        return (
            EngineReceipt.create(
                claim=claim,
                engine=self.name,
                engine_version=self.version,
                capability=self.capability,
                role=self.role,
                status=observation.status,
                stance=observation.stance,
                native_verdict=observation.native_verdict,
                confidence=observation.confidence,
                witness=observation.witness,
                detail=observation.detail,
                assumptions=observation.assumptions,
                duration_ms=(time.perf_counter() - started) * 1000,
            ),
        )


class EvidenceGroundingGate:
    name = "evidence_grounding"
    capabilities = frozenset({Capability.GROUNDING})
    role = GateRole.CHECKER
    cost_tier = 0

    def evaluate(self, claim: ClaimEnvelope) -> Sequence[EngineReceipt]:
        if not claim.evidence:
            stance, verdict, detail, confidence = (
                Stance.UNRESOLVED,
                "NO_EVIDENCE",
                "claim contains no evidence references",
                0.0,
            )
        else:
            mismatches: list[str] = []
            resolved = 0
            for evidence in claim.evidence:
                if evidence.content is None:
                    continue
                resolved += 1
                actual = "sha256:" + hashlib.sha256(evidence.content.encode("utf-8")).hexdigest()
                if evidence.content_hash is not None and actual != evidence.content_hash:
                    mismatches.append(evidence.locator)
            if mismatches:
                stance, verdict, detail, confidence = (
                    Stance.CONTRADICT,
                    "HASH_MISMATCH",
                    f"content hash mismatch: {mismatches}",
                    1.0,
                )
            elif resolved == 0:
                stance, verdict, detail, confidence = (
                    Stance.UNRESOLVED,
                    "POINTERS_UNRESOLVED",
                    "evidence pointers exist but contain no accessed content",
                    0.0,
                )
            else:
                stance, verdict, detail, confidence = (
                    Stance.SUPPORT,
                    "GROUNDED",
                    f"resolved {resolved} of {len(claim.evidence)} evidence references",
                    resolved / len(claim.evidence),
                )
        return (
            EngineReceipt.create(
                claim=claim,
                engine=self.name,
                capability=Capability.GROUNDING,
                role=self.role,
                stance=stance,
                native_verdict=verdict,
                confidence=confidence,
                detail=detail,
            ),
        )


class PronoiaHonestyGate:
    name = "pronoia_honesty"
    capabilities = frozenset({Capability.HONESTY})
    role = GateRole.SKEPTIC
    cost_tier = 1

    def __init__(self, grounding_of: Callable[[bytes, bytes], tuple[float, float]], threshold: float = 0.5):
        self.grounding_of = grounding_of
        self.threshold = threshold

    def evaluate(self, claim: ClaimEnvelope) -> Sequence[EngineReceipt]:
        evidence = "\n".join(item.content or "" for item in claim.evidence).encode("utf-8")
        grounding, fabricated = self.grounding_of(evidence, claim.text.encode("utf-8"))
        honest = grounding >= self.threshold
        return (
            EngineReceipt.create(
                claim=claim,
                engine=self.name,
                capability=Capability.HONESTY,
                role=self.role,
                stance=Stance.SUPPORT if honest else Stance.UNRESOLVED,
                native_verdict="HONEST" if honest else "UNGROUNDED",
                confidence=grounding,
                witness={"grounding": grounding, "fabricated_bits": fabricated},
                detail=f"minimum grounding={self.threshold:.3f}",
            ),
        )


class DualZfcCategoryGate:
    """Expose the two halves of DualEngineBridge as two independent receipts."""

    name = "dual_zfc_category"
    capabilities = frozenset({Capability.LOGIC, Capability.STRUCTURE})
    role = GateRole.ARBITER
    cost_tier = 3

    def __init__(self, bridge: Any, *, domain: str = "") -> None:
        self.bridge = bridge
        self.domain = domain

    def evaluate(self, claim: ClaimEnvelope) -> Sequence[EngineReceipt]:
        if claim.subject is None or claim.relation is None or claim.obj is None:
            raise ValueError("dual engine requires subject, relation, and object")
        result = self.bridge.query(claim.subject, claim.obj, claim.relation, domain=self.domain)
        delta = getattr(getattr(result, "delta_type", None), "name", "UNKNOWN")
        return (
            EngineReceipt.create(
                claim=claim,
                engine="zfc",
                capability=Capability.LOGIC,
                role=self.role,
                stance=Stance.SUPPORT if result.zfc_says else Stance.UNRESOLVED,
                native_verdict=f"{delta}:ZFC_{'YES' if result.zfc_says else 'NO'}",
                confidence=result.zfc_confidence,
                witness=result.zfc_witness,
                detail=f"rank_gap={result.zfc_rank_gap}",
            ),
            EngineReceipt.create(
                claim=claim,
                engine="category",
                capability=Capability.STRUCTURE,
                role=self.role,
                stance=Stance.SUPPORT if result.cat_says else Stance.UNRESOLVED,
                native_verdict=f"{delta}:CAT_{'YES' if result.cat_says else 'NO'}",
                confidence=result.cat_confidence,
                witness={"paths": result.cat_paths, "lengths": result.cat_path_lengths},
                detail=getattr(result, "cat_explanation", ""),
            ),
        )


class CogGate:
    name = "cog"
    capabilities = frozenset({Capability.COHERENCE})
    role = GateRole.ARBITER
    cost_tier = 2

    def __init__(self, engine: Any, claim_factory: Callable[[ClaimEnvelope], Any]):
        self.engine = engine
        self.claim_factory = claim_factory

    def evaluate(self, claim: ClaimEnvelope) -> Sequence[EngineReceipt]:
        result = self.engine.check_claim(self.claim_factory(claim))
        native = getattr(result.status, "value", str(result.status)).upper()
        stance = {
            "AGREE": Stance.SUPPORT,
            "REJECT": Stance.CONTRADICT,
        }.get(native, Stance.UNRESOLVED)
        return (
            EngineReceipt.create(
                claim=claim,
                engine=self.name,
                capability=Capability.COHERENCE,
                role=self.role,
                stance=stance,
                native_verdict=native,
                confidence=result.confidence,
                witness={"paths": result.supporting_paths, "contradictions": result.contradictions},
                detail=f"tier={result.tier_reached}; {result.explanation}",
                duration_ms=getattr(result, "computation_time_ms", 0.0),
            ),
        )


class WrightConstructionGate:
    name = "operadum_wright"
    capabilities = frozenset({Capability.CONSTRUCTION})
    role = GateRole.ADVOCATE
    cost_tier = 2

    def __init__(self, wright: Any, spec_for: Callable[[ClaimEnvelope], Any]):
        self.wright = wright
        self.spec_for = spec_for

    def evaluate(self, claim: ClaimEnvelope) -> Sequence[EngineReceipt]:
        result = self.wright.synthesize(self.spec_for(claim))
        native = getattr(result.verdict, "value", str(result.verdict)).upper()
        if native == "BUILDABLE":
            stance = Stance.SUPPORT
        elif native == "IMPOSSIBLE":
            stance = Stance.CONTRADICT
        else:
            stance = Stance.UNRESOLVED
        construction = getattr(result, "construction", None)
        witness = None
        if construction is not None:
            witness = {"wiring": construction.wiring, "cost": construction.cost, "tier": result.tier}
        return (
            EngineReceipt.create(
                claim=claim,
                engine=self.name,
                capability=Capability.CONSTRUCTION,
                role=self.role,
                stance=stance,
                native_verdict=native,
                confidence=1.0 if stance == Stance.SUPPORT else 0.0,
                witness=witness,
                detail=result.reason,
            ),
        )


class ExperimentalGate(CallableGate):
    """Mark an otherwise callable engine as incapable of satisfying policy yet."""

    def evaluate(self, claim: ClaimEnvelope) -> Sequence[EngineReceipt]:
        receipts = super().evaluate(claim)
        return tuple(
            EngineReceipt.create(
                claim=claim,
                engine=receipt.engine,
                engine_version=receipt.engine_version,
                capability=receipt.capability,
                role=receipt.role,
                status=ReceiptStatus.EXPERIMENTAL,
                stance=receipt.stance,
                native_verdict=receipt.native_verdict,
                confidence=receipt.confidence,
                witness=receipt.witness,
                detail=receipt.detail,
                assumptions=receipt.assumptions,
                duration_ms=receipt.duration_ms,
            )
            for receipt in receipts
        )

