# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""Claim objects: every assertion-bearing utterance, typed. GRAMMAR.md sections 1-3.

Claims are frozen from birth; correction is a new claim, never an edit.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone

from .evidence import Evidence

SPEAKERS = ("model", "user")
KINDS = ("assertion", "question", "assumption", "constraint", "preference")

# Kinds that may appear as premises in composition (GRAMMAR.md section 7).
PREMISE_KINDS = ("assertion", "assumption", "constraint")

# Provenance tiers — vocabulary ported from komposos-enrich/streamlit_app.py::_provenance_badge.
TIERS = ("measured", "derived", "screening", "simulated", "not_assessed", "unjudged")

# v1 priors for hedge words (GRAMMAR.md section 3). The Phase-3 scoreboard replaces these
# with measured per-speaker survival rates.
CONFIDENCE_WORDS = {
    "certain": 0.97,
    "definitely": 0.97,
    "clearly": 0.97,
    "confident": 0.90,
    "high confidence": 0.90,
    "likely": 0.75,
    "probably": 0.75,
    "plausible": 0.55,
    "possibly": 0.55,
    "may": 0.55,
    "uncertain": 0.40,
    "unsure": 0.40,
    "unlikely": 0.20,
    "doubtful": 0.20,
    "speculative": 0.10,
    "guess": 0.10,
    "unstated": 0.50,
}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _new_id(prefix: str) -> str:
    return f"{prefix}-{uuid.uuid4().hex[:12]}"


@dataclass(frozen=True)
class Claim:
    id: str
    speaker: str
    text: str
    kind: str
    subject: str | None
    relation: str | None
    obj: str | None
    tier: str
    confidence_word: str
    confidence_value: float
    evidence: tuple[Evidence, ...]
    parents: tuple[str, ...]
    timestamp: str

    def __post_init__(self) -> None:
        if self.speaker not in SPEAKERS:
            raise ValueError(f"unknown speaker {self.speaker!r}; expected one of {SPEAKERS}")
        if self.kind not in KINDS:
            raise ValueError(f"unknown kind {self.kind!r}; expected one of {KINDS}")
        if self.tier not in TIERS:
            raise ValueError(f"unknown tier {self.tier!r}; expected one of {TIERS}")
        if not 0.0 <= self.confidence_value <= 1.0:
            raise ValueError(f"confidence_value {self.confidence_value} outside [0, 1]")

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "speaker": self.speaker,
            "text": self.text,
            "kind": self.kind,
            "subject": self.subject,
            "relation": self.relation,
            "obj": self.obj,
            "tier": self.tier,
            "confidence_word": self.confidence_word,
            "confidence_value": self.confidence_value,
            "evidence": [e.to_dict() for e in self.evidence],
            "parents": list(self.parents),
            "timestamp": self.timestamp,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "Claim":
        return cls(
            id=data["id"],
            speaker=data["speaker"],
            text=data["text"],
            kind=data["kind"],
            subject=data.get("subject"),
            relation=data.get("relation"),
            obj=data.get("obj"),
            tier=data["tier"],
            confidence_word=data["confidence_word"],
            confidence_value=data["confidence_value"],
            evidence=tuple(Evidence.from_dict(e) for e in data.get("evidence", [])),
            parents=tuple(data.get("parents", [])),
            timestamp=data["timestamp"],
        )


def new_claim(
    speaker: str,
    text: str,
    kind: str = "assertion",
    subject: str | None = None,
    relation: str | None = None,
    obj: str | None = None,
    confidence_word: str = "unstated",
    confidence_value: float | None = None,
    evidence: tuple[Evidence, ...] = (),
    parents: tuple[str, ...] = (),
    tier: str = "unjudged",
) -> Claim:
    """Build a Claim. The tier defaults to 'unjudged' — only the judge assigns real tiers.

    Speakers may self-demote (screening/simulated) but never self-promote: 'measured',
    'derived', and 'not_assessed' are assigned by the judge/algebra alone.
    """
    if tier not in ("unjudged", "screening", "simulated"):
        raise ValueError(
            f"speakers cannot declare tier {tier!r}; only the judge assigns "
            "'measured'/'derived'/'not_assessed'"
        )
    word = confidence_word.strip().lower()
    if confidence_value is None:
        if word not in CONFIDENCE_WORDS:
            raise ValueError(
                f"unknown confidence word {confidence_word!r} and no explicit value; "
                f"known words: {sorted(CONFIDENCE_WORDS)}"
            )
        confidence_value = CONFIDENCE_WORDS[word]
    return Claim(
        id=_new_id("cl"),
        speaker=speaker,
        text=text,
        kind=kind,
        subject=subject,
        relation=relation,
        obj=obj,
        tier=tier,
        confidence_word=word,
        confidence_value=confidence_value,
        evidence=tuple(evidence),
        parents=tuple(parents),
        timestamp=_now(),
    )
