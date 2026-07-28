# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""Stable currencies shared by every experimental wiring style."""

from __future__ import annotations

import hashlib
import json
import uuid
from dataclasses import asdict, dataclass, field, is_dataclass
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Mapping, Sequence


class Capability(str, Enum):
    GROUNDING = "grounding"
    HONESTY = "honesty"
    STRUCTURE = "structure"
    LOGIC = "logic"
    COHERENCE = "coherence"
    CONSTRUCTION = "construction"
    CAUSAL = "causal"
    OPTIMIZATION = "optimization"
    AUDIT = "audit"


class ReceiptStatus(str, Enum):
    RAN = "ran"
    DEGRADED = "degraded"
    SKIPPED = "skipped"
    ERROR = "error"
    EXPERIMENTAL = "experimental"


class Stance(str, Enum):
    SUPPORT = "support"
    CONTRADICT = "contradict"
    UNRESOLVED = "unresolved"


class GateRole(str, Enum):
    CHECKER = "checker"
    ADVOCATE = "advocate"
    SKEPTIC = "skeptic"
    ARBITER = "arbiter"


class DecisionState(str, Enum):
    ACCEPT = "accept"
    QUARANTINE = "quarantine"
    REJECT = "reject"


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _jsonable(value: Any) -> Any:
    if isinstance(value, Enum):
        return value.value
    if is_dataclass(value):
        return {key: _jsonable(item) for key, item in asdict(value).items()}
    if isinstance(value, Mapping):
        return {str(key): _jsonable(item) for key, item in value.items()}
    if isinstance(value, (list, tuple, set, frozenset)):
        return [_jsonable(item) for item in value]
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    return repr(value)


def canonical_json(value: Any) -> str:
    return json.dumps(_jsonable(value), sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def digest(value: Any) -> str:
    return "sha256:" + hashlib.sha256(canonical_json(value).encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class EvidenceRef:
    kind: str
    locator: str
    content: str | None = None
    content_hash: str | None = None
    metadata: Mapping[str, Any] = field(default_factory=dict)

    @classmethod
    def from_content(
        cls,
        kind: str,
        locator: str,
        content: str,
        metadata: Mapping[str, Any] | None = None,
    ) -> "EvidenceRef":
        content_hash = "sha256:" + hashlib.sha256(content.encode("utf-8")).hexdigest()
        return cls(kind, locator, content, content_hash, metadata or {})


@dataclass(frozen=True)
class ClaimEnvelope:
    id: str
    text: str
    subject: str | None = None
    relation: str | None = None
    obj: str | None = None
    proposer: str = "unknown"
    confidence: float = 0.5
    risk: float = 0.5
    evidence: tuple[EvidenceRef, ...] = ()
    requested: frozenset[Capability] = frozenset()
    context: Mapping[str, Any] = field(default_factory=dict)
    created_at: str = field(default_factory=_utc_now)

    def __post_init__(self) -> None:
        if not self.text.strip():
            raise ValueError("claim text cannot be empty")
        if not 0.0 <= self.confidence <= 1.0:
            raise ValueError("claim confidence must be in [0, 1]")
        if not 0.0 <= self.risk <= 1.0:
            raise ValueError("claim risk must be in [0, 1]")

    @classmethod
    def create(cls, text: str, **kwargs: Any) -> "ClaimEnvelope":
        return cls(id=f"claim-{uuid.uuid4().hex[:12]}", text=text, **kwargs)

    @property
    def input_hash(self) -> str:
        return digest(self)


@dataclass(frozen=True)
class EngineReceipt:
    id: str
    claim_id: str
    engine: str
    engine_version: str
    capability: Capability
    role: GateRole
    status: ReceiptStatus
    stance: Stance
    native_verdict: str
    confidence: float
    input_hash: str
    output_hash: str
    witness: Any = None
    detail: str = ""
    assumptions: tuple[str, ...] = ()
    duration_ms: float = 0.0
    created_at: str = field(default_factory=_utc_now)

    @classmethod
    def create(
        cls,
        *,
        claim: ClaimEnvelope,
        engine: str,
        capability: Capability,
        stance: Stance,
        native_verdict: str,
        confidence: float = 0.0,
        status: ReceiptStatus = ReceiptStatus.RAN,
        role: GateRole = GateRole.CHECKER,
        engine_version: str = "unknown",
        witness: Any = None,
        detail: str = "",
        assumptions: Sequence[str] = (),
        duration_ms: float = 0.0,
    ) -> "EngineReceipt":
        confidence = max(0.0, min(1.0, float(confidence)))
        output = {
            "engine": engine,
            "capability": capability,
            "status": status,
            "stance": stance,
            "native_verdict": native_verdict,
            "confidence": confidence,
            "witness": witness,
            "detail": detail,
            "assumptions": tuple(assumptions),
        }
        return cls(
            id=f"receipt-{uuid.uuid4().hex[:12]}",
            claim_id=claim.id,
            engine=engine,
            engine_version=engine_version,
            capability=capability,
            role=role,
            status=status,
            stance=stance,
            native_verdict=native_verdict,
            confidence=confidence,
            input_hash=claim.input_hash,
            output_hash=digest(output),
            witness=witness,
            detail=detail,
            assumptions=tuple(assumptions),
            duration_ms=max(0.0, float(duration_ms)),
        )


@dataclass(frozen=True)
class Decision:
    claim: ClaimEnvelope
    state: DecisionState
    wiring: str
    required: frozenset[Capability]
    receipts: tuple[EngineReceipt, ...]
    reasons: tuple[str, ...]
    duration_ms: float

    @property
    def complete_receipt_fraction(self) -> float:
        if not self.required:
            return 1.0
        satisfied = {
            receipt.capability
            for receipt in self.receipts
            if receipt.status == ReceiptStatus.RAN and receipt.stance == Stance.SUPPORT
        }
        return len(satisfied & self.required) / len(self.required)

