# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""Tiered adapters for citation-standing engines (e.g. aletheia's law vertical).

These gates never import aletheia. Callables and plain-dict citation records
are injected, mirroring ``PronoiaHonestyGate`` and ``AletheiaAuditSink``. A
citation record is what a lookup source knows about one citation string:

    {"cite": str, "found": bool, "case_name": str | None, "url": str | None,
     "cluster_id": int | None, "hits": int, "note": str,
     "candidates": [{"case_name": ..., "url": ..., "cluster_id": ..., ...}]}

Claim contract: ``context["cites"]`` holds the primary + parallel citation
strings, ``context["case_name"]`` the brief's own rendering of the case name,
``context["quotes"]`` any quoted passages attributed to the authority.

Stance mapping is fail-closed, following aletheia's law-standing rules. An
earlier draft treated party-name disagreement as an explicit CONTRADICT; the
2026-07-19 live run over five Supreme Court briefs refuted that: all five
"contradictions" were correctly cited cases whose captions were Bluebook-
abbreviated (``U.S. v. Va.``, ``DHS``) or reversed on appeal (``Ball v.
United States`` / ``United States v. Ball``). Token-level name disagreement is
review-queue signal (NAME_MISMATCH -> quarantine), never refutation; CONTRADICT
is reserved for affirmative evidence, such as a quote absent from the opinion.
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

Record = Mapping[str, Any]
Resolver = Callable[[str], Record | None]
NamesAgree = Callable[[str | None, str | None], bool | None]
QuoteChecker = Callable[[ClaimEnvelope, str], tuple[bool | None, str]]
NameSearch = Callable[[str], Sequence[Record]]

_CANDIDATE_KEYS = ("case_name", "url", "cluster_id", "court", "date")


def _effective(record: Record, case_name: str | None, names_agree: NamesAgree) -> Record:
    """Prefer the candidate whose parties match the brief (parallel-reporter
    collisions otherwise hand back the wrong case)."""
    candidates = record.get("candidates") or ()
    if record.get("found") and len(candidates) > 1:
        for candidate in candidates:
            if names_agree(case_name, candidate.get("case_name")) is True:
                merged = dict(record)
                merged.update({key: candidate.get(key) for key in _CANDIDATE_KEYS})
                merged["note"] = "selected by party-name agreement"
                return merged
    return record


def _witness(record: Record) -> dict[str, Any]:
    return {key: record.get(key) for key in ("cite", "case_name", "url", "cluster_id", "hits", "note")}


class FallbackResolver:
    """A resolver that consults a secondary source when the primary comes up
    empty. Both are injected ``cite -> record | None`` callables.

    Motivation (live run 2026-07-20): CourtListener's exact citation-lookup
    endpoint returned NOT_FOUND for citations its own search endpoint resolves
    (``600 U.S. 477`` -> Biden v. Nebraska). Chaining a fuzzy secondary behind
    the exact primary recovers those without any new data source. The secondary
    is only paid on a primary miss, and it never forces acceptance: a recovered
    record still faces ``judge_citation``'s fail-closed name agreement, so a
    fuzzy hit whose parties disagree lands in review, not in ``VERIFIED``.

    ``fallback_calls`` and ``recovered`` make the secondary's cost and yield
    measurable.
    """

    def __init__(self, primary: Resolver, secondary: Resolver) -> None:
        self.primary = primary
        self.secondary = secondary
        self.fallback_calls = 0
        self.recovered: list[str] = []

    def __call__(self, cite: str) -> Record | None:
        record = self.primary(cite)
        if record is not None and record.get("found"):
            return record
        self.fallback_calls += 1
        alternate = self.secondary(cite)
        if alternate is not None and alternate.get("found"):
            self.recovered.append(cite)
            return alternate
        return alternate if alternate is not None else record


def judge_citation(
    case_name: str | None,
    records: Sequence[Record | None],
    names_agree: NamesAgree,
) -> tuple[Stance, str, float, Any] | None:
    """Fold lookup records for one authority into (stance, verdict, confidence,
    witness); ``None`` means no record was available at all (a source miss)."""
    resolved: list[tuple[bool | None, Record]] = []
    saw_record = False
    for record in records:
        if record is None:
            continue
        saw_record = True
        if not record.get("found"):
            continue
        effective = _effective(record, case_name, names_agree)
        match = names_agree(case_name, effective.get("case_name"))
        if match is True:
            return Stance.SUPPORT, "VERIFIED", 0.95, _witness(effective)
        resolved.append((match, effective))
    for match, effective in resolved:
        if match is False:
            return Stance.UNRESOLVED, "NAME_MISMATCH", 0.3, _witness(effective)
    if resolved:
        return Stance.UNRESOLVED, "UNCONFIRMED_MATCH", 0.3, _witness(resolved[0][1])
    if saw_record:
        return Stance.UNRESOLVED, "NOT_FOUND", 0.2, None
    return None


def _cites(claim: ClaimEnvelope) -> list[str]:
    cites = list(claim.context.get("cites") or ())
    if not cites and claim.obj:
        cites = [claim.obj]
    return cites


class _CitationGate:
    """Shared body: resolve each cite through a source, judge fail-closed."""

    capabilities = frozenset({Capability.GROUNDING})
    role = GateRole.CHECKER
    name = "citation"
    cost_tier = 0
    miss_status = ReceiptStatus.SKIPPED
    miss_verdict = "SOURCE_MISS"

    def __init__(self, resolve: Resolver, names_agree: NamesAgree, engine_version: str = "unknown") -> None:
        self._resolve = resolve
        self._names_agree = names_agree
        self.engine_version = engine_version

    def evaluate(self, claim: ClaimEnvelope) -> Sequence[EngineReceipt]:
        started = time.perf_counter()
        cites = _cites(claim)
        records = [self._resolve(cite) for cite in cites]
        judged = judge_citation(claim.context.get("case_name"), records, self._names_agree)
        duration = (time.perf_counter() - started) * 1000
        if judged is None:
            return [
                EngineReceipt.create(
                    claim=claim,
                    engine=self.name,
                    engine_version=self.engine_version,
                    capability=Capability.GROUNDING,
                    role=self.role,
                    status=self.miss_status,
                    stance=Stance.UNRESOLVED,
                    native_verdict=self.miss_verdict,
                    detail=f"no records for {cites}",
                    duration_ms=duration,
                )
            ]
        stance, verdict, confidence, witness = judged
        return [
            EngineReceipt.create(
                claim=claim,
                engine=self.name,
                engine_version=self.engine_version,
                capability=Capability.GROUNDING,
                role=self.role,
                stance=stance,
                native_verdict=verdict,
                confidence=confidence,
                witness=witness,
                duration_ms=duration,
            )
        ]


class CitationCacheGate(_CitationGate):
    """Tier 0: consult previously harvested lookups only; a miss is a SKIP."""

    name = "citation_cache"
    cost_tier = 0
    miss_status = ReceiptStatus.SKIPPED
    miss_verdict = "CACHE_MISS"


class CitationLookupGate(_CitationGate):
    """Tier 1: a live (or live-equivalent) citation database lookup; a miss
    means the source itself was unavailable, which is DEGRADED, not silence."""

    name = "courtlistener"
    cost_tier = 1
    miss_status = ReceiptStatus.DEGRADED
    miss_verdict = "LOOKUP_UNAVAILABLE"


class QuoteAttributionGate:
    """Tier 2: does each quoted passage actually appear in the opinion text?

    ``check_quote(claim, quote)`` returns (ok, why): True/False when checkable,
    None when it could not be checked (no resolution, no text access) — which
    degrades the receipt rather than vanishing.
    """

    name = "opinion_quotes"
    capabilities = frozenset({Capability.COHERENCE})
    role = GateRole.CHECKER
    cost_tier = 2

    def __init__(self, check_quote: QuoteChecker, engine_version: str = "unknown") -> None:
        self._check_quote = check_quote
        self.engine_version = engine_version

    def evaluate(self, claim: ClaimEnvelope) -> Sequence[EngineReceipt]:
        started = time.perf_counter()
        quotes = list(claim.context.get("quotes") or ())
        if not quotes:
            return [
                EngineReceipt.create(
                    claim=claim,
                    engine=self.name,
                    engine_version=self.engine_version,
                    capability=Capability.COHERENCE,
                    role=self.role,
                    status=ReceiptStatus.SKIPPED,
                    stance=Stance.UNRESOLVED,
                    native_verdict="NO_QUOTES",
                    duration_ms=(time.perf_counter() - started) * 1000,
                )
            ]
        outcomes = [(quote, *self._check_quote(claim, quote)) for quote in quotes]
        witness = [{"quote": quote[:80], "ok": ok, "why": why} for quote, ok, why in outcomes]
        duration = (time.perf_counter() - started) * 1000
        if any(ok is False for _, ok, _ in outcomes):
            stance, verdict, status, confidence = Stance.CONTRADICT, "QUOTE_NOT_IN_OPINION", ReceiptStatus.RAN, 0.9
        elif any(ok is None for _, ok, _ in outcomes):
            stance, verdict, status, confidence = Stance.UNRESOLVED, "UNCHECKABLE", ReceiptStatus.DEGRADED, 0.0
        else:
            stance, verdict, status, confidence = Stance.SUPPORT, "QUOTES_PRESENT", ReceiptStatus.RAN, 0.9
        return [
            EngineReceipt.create(
                claim=claim,
                engine=self.name,
                engine_version=self.engine_version,
                capability=Capability.COHERENCE,
                role=self.role,
                status=status,
                stance=stance,
                native_verdict=verdict,
                confidence=confidence,
                witness=witness,
                duration_ms=duration,
            )
        ]


class NameYearGate:
    """Grounding by party-name search confirmed with the decision year.

    Recovers cases the citation endpoints miss because the brief cites one
    reporter and the database indexes another (``573 U.S. 169`` vs the stored
    ``134 S. Ct. 2259``; live diagnosis 2026-07-20 — the case is present, the
    parallel citation is not in the lookup index). Party name alone is unsafe
    (it once matched 'Miller v. United Airlines' to 'Dickey v. United States'),
    so confirmation requires BOTH party agreement AND the brief's decision year
    matching a candidate's filing date. Name agreement without a year match is
    review signal (NAME_ONLY), never acceptance.

    ``search_by_name(name)`` returns candidate records: ``case_name`` and a
    ``date`` (ISO filing date). ``claim.context`` supplies ``case_name`` and
    ``year`` (four-digit string).
    """

    name = "name_year"
    capabilities = frozenset({Capability.GROUNDING})
    role = GateRole.CHECKER
    cost_tier = 2

    def __init__(self, search_by_name: NameSearch, names_agree: NamesAgree, engine_version: str = "unknown") -> None:
        self._search = search_by_name
        self._names_agree = names_agree
        self.engine_version = engine_version

    def _receipt(self, claim, status, stance, verdict, confidence, witness, duration):
        return EngineReceipt.create(
            claim=claim,
            engine=self.name,
            engine_version=self.engine_version,
            capability=Capability.GROUNDING,
            role=self.role,
            status=status,
            stance=stance,
            native_verdict=verdict,
            confidence=confidence,
            witness=witness,
            duration_ms=duration,
        )

    def evaluate(self, claim: ClaimEnvelope) -> Sequence[EngineReceipt]:
        started = time.perf_counter()
        name = claim.context.get("case_name")
        year = claim.context.get("year")
        elapsed = lambda: (time.perf_counter() - started) * 1000
        if not name:
            return [self._receipt(claim, ReceiptStatus.SKIPPED, Stance.UNRESOLVED, "NO_NAME", 0.0, None, elapsed())]
        matches = [
            candidate for candidate in self._search(name)
            if self._names_agree(name, candidate.get("case_name")) is True
        ]
        if not matches:
            return [self._receipt(claim, ReceiptStatus.RAN, Stance.UNRESOLVED, "NAME_NOT_FOUND", 0.15, None, elapsed())]
        if year:
            confirmed = next((c for c in matches if (c.get("date") or "").startswith(str(year))), None)
            if confirmed is not None:
                witness = {"case_name": confirmed.get("case_name"), "date": confirmed.get("date"),
                           "url": confirmed.get("url"), "confirmed_by": "party name + decision year"}
                return [self._receipt(claim, ReceiptStatus.RAN, Stance.SUPPORT, "VERIFIED_NAME_YEAR", 0.9, witness, elapsed())]
        witness = {"case_name": matches[0].get("case_name"), "brief_year": year,
                   "candidate_dates": [c.get("date") for c in matches[:5]]}
        return [self._receipt(claim, ReceiptStatus.RAN, Stance.UNRESOLVED, "NAME_ONLY", 0.3, witness, elapsed())]
