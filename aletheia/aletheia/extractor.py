# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""Claim extraction v1 — deliberately dumb (GRAMMAR.md section 10; HANDOFF P2).

Regex recognizers propose claims from free text. Extraction is a PROPOSER in the
sense of design law 1: a Proposal is not a Claim, carries no verdict, and earns
nothing until it is turned into a claim, recorded, and judged like anything else.
The core recognizers are domain-free (file paths, URLs); domain vocabularies
(legal citations, tickets, ...) are passed in by the caller and live outside core.

Honesty note: this extractor WILL miss things — that is the accepted price of
having no LLM in the loop. Misses must be measured and logged, never papered over.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Callable

from .claims import Claim, new_claim
from .evidence import Evidence

# How much surrounding text a proposal keeps as its plain-language context.
CONTEXT = 120


@dataclass(frozen=True)
class Recognizer:
    """One pattern that turns a regex match into proposed claim fields."""
    name: str
    pattern: re.Pattern
    build: Callable[[re.Match], dict]  # -> subject/relation/obj/evidence_kind/locator


@dataclass(frozen=True)
class Proposal:
    """A candidate claim. NOT a claim: no verdict, no standing, no tier."""
    recognizer: str
    subject: str
    relation: str
    obj: str | None
    evidence_kind: str
    locator: str
    context: str
    span: tuple[int, int]


def _path_build(m: re.Match) -> dict:
    return {"subject": m.group(0), "relation": "refers_to", "obj": None,
            "evidence_kind": "file", "locator": m.group(0)}


def _url_build(m: re.Match) -> dict:
    return {"subject": m.group(0).rstrip(".,)"), "relation": "refers_to", "obj": None,
            "evidence_kind": "url", "locator": m.group(0).rstrip(".,)")}


DEFAULT_RECOGNIZERS = (
    Recognizer("file_path",
               re.compile(r"[\w][\w./\\-]*\.(?:py|md|json|jsonl|csv|txt|yaml|toml|js|ts|html)\b"),
               _path_build),
    Recognizer("url", re.compile(r"https?://\S+"), _url_build),
)


def extract(text: str,
            recognizers: tuple[Recognizer, ...] = DEFAULT_RECOGNIZERS) -> list[Proposal]:
    """Run every recognizer over the text; dedupe by (subject, relation), keep first."""
    proposals: list[Proposal] = []
    seen: set[tuple[str, str]] = set()
    for rec in recognizers:
        for m in rec.pattern.finditer(text):
            fields = rec.build(m)
            if fields is None:
                continue
            key = (fields["subject"].strip().lower(), fields["relation"])
            if key in seen:
                continue
            seen.add(key)
            lo, hi = m.span()
            proposals.append(Proposal(
                recognizer=rec.name,
                context=" ".join(text[max(0, lo - CONTEXT):hi + CONTEXT].split()),
                span=(lo, hi),
                **fields,
            ))
    proposals.sort(key=lambda p: p.span)
    return proposals


def to_claim(proposal: Proposal, speaker: str,
             confidence_word: str = "unstated") -> Claim:
    """Promote a proposal to an (unjudged, unrecorded) claim — the caller must still
    record it and have it judged; extraction buys nothing at the gate."""
    return new_claim(
        speaker=speaker,
        text=proposal.context,
        subject=proposal.subject,
        relation=proposal.relation,
        obj=proposal.obj,
        confidence_word=confidence_word,
        evidence=(Evidence(proposal.evidence_kind, proposal.locator),),
    )
