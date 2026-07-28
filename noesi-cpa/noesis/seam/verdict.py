# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""Canonical verdict envelope shared by independently implemented monitors.

The domain checker owns the meaning of agreement.  GRID may use relative
discrepancy between presheaf sections; SEC may use a Gray-category
modification; CHEM may judge a material interface or strategy coherence.
SILICON may compare EDA views, mask-decomposition methods, or semiconductor
interfaces.  Noesis does not flatten those checks into one fake scalar.  It
validates, deduplicates, and receipts their results in this common envelope.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import hashlib
import json
import math
from typing import Literal


VerdictName = Literal[
    "AGREE",
    "TENSION",
    "CLASH",
    "ORPHAN",
    "AMBIGUOUS",
    "ERROR",
]

SCHEMA_VERSION = "noesis-seam-verdict-v1"
_VERDICTS = {"AGREE", "TENSION", "CLASH", "ORPHAN", "AMBIGUOUS", "ERROR"}
_PAIRED = {"AGREE", "TENSION", "CLASH"}


@dataclass(frozen=True)
class SeamVerdict:
    """One domain-owned decision with enough evidence to audit it."""

    domain: str
    key: tuple
    verdict: VerdictName
    policy: str
    sources: tuple[str, ...]
    score: float | None = None
    reason: str = ""
    evidence: dict = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not self.domain.strip():
            raise ValueError("domain must be non-empty")
        if not isinstance(self.key, tuple) or not self.key:
            raise ValueError("key must be a non-empty tuple")
        if self.verdict not in _VERDICTS:
            raise ValueError(f"unknown seam verdict: {self.verdict!r}")
        if not self.policy.strip():
            raise ValueError("policy must identify the domain checker")
        if len(set(self.sources)) != len(self.sources):
            raise ValueError("sources must be distinct")
        if self.verdict in _PAIRED and len(self.sources) < 2:
            raise ValueError(f"{self.verdict} requires at least two sources")
        if self.verdict == "ORPHAN" and len(self.sources) != 1:
            raise ValueError("ORPHAN requires exactly one observed source")
        if self.score is not None and (not math.isfinite(self.score) or self.score < 0):
            raise ValueError("score must be finite and non-negative")
        try:
            json.dumps(self.evidence, sort_keys=True, allow_nan=False)
        except (TypeError, ValueError) as exc:
            raise ValueError("evidence must be finite JSON data") from exc

    @property
    def receipt_id(self) -> str:
        payload = json.dumps(
            self.to_dict(include_receipt_id=False),
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
            allow_nan=False,
        ).encode("utf-8")
        return hashlib.sha256(payload).hexdigest()

    def to_dict(self, *, include_receipt_id: bool = True) -> dict:
        out = {
            "schema_version": SCHEMA_VERSION,
            "domain": self.domain,
            "key": list(self.key),
            "verdict": self.verdict,
            "policy": self.policy,
            "sources": list(self.sources),
            "score": self.score,
            "reason": self.reason,
            "evidence": self.evidence,
        }
        if include_receipt_id:
            out["receipt_id"] = self.receipt_id
        return out

    @classmethod
    def from_dict(cls, data: dict) -> "SeamVerdict":
        schema = data.get("schema_version", SCHEMA_VERSION)
        if schema != SCHEMA_VERSION:
            raise ValueError(f"unsupported seam verdict schema: {schema!r}")
        verdict = cls(
            domain=str(data["domain"]),
            key=tuple(data["key"]),
            verdict=data["verdict"],
            policy=str(data["policy"]),
            sources=tuple(str(source) for source in data.get("sources", [])),
            score=data.get("score"),
            reason=str(data.get("reason", "")),
            evidence=dict(data.get("evidence", {})),
        )
        claimed = data.get("receipt_id")
        if claimed is not None and claimed != verdict.receipt_id:
            raise ValueError("receipt_id does not match canonical verdict content")
        return verdict
