# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""No-network tests for the tiered citation gates and their stance mapping."""

from __future__ import annotations

from halotheia import Capability, ClaimEnvelope, WiringLab
from halotheia.contracts import DecisionState, ReceiptStatus, Stance
from halotheia.law_gates import (
    CitationCacheGate,
    CitationLookupGate,
    FallbackResolver,
    NameYearGate,
    QuoteAttributionGate,
    judge_citation,
)
from halotheia.policy import ConstitutionalPolicy
from halotheia.wirings import AdaptiveWiring, CouncilWiring, SequentialWiring


def names_agree(mine: str | None, theirs: str | None) -> bool | None:
    """Stand-in honoring the real contract: None = could not check."""
    if not mine or not theirs:
        return None
    return mine == theirs


def record(cite: str = "1 U.S. 1", *, found: bool = True, case_name: str | None = "Smith v. Jones",
           cluster_id: int | None = 7, candidates: list | None = None) -> dict:
    return {
        "cite": cite, "found": found, "case_name": case_name, "url": "https://x/",
        "cluster_id": cluster_id, "hits": 1 if found else 0, "note": "",
        "candidates": candidates or [],
    }


def claim(cites: tuple[str, ...] = ("1 U.S. 1",), case_name: str = "Smith v. Jones",
          quotes: tuple[str, ...] = (), year: str | None = None) -> ClaimEnvelope:
    return ClaimEnvelope.create(
        text=f"{case_name} is correctly cited as {cites[0]}",
        subject=case_name,
        relation="cited_as",
        obj=cites[0],
        context={"cites": list(cites), "case_name": case_name, "quotes": list(quotes), "year": year},
        requested=frozenset({Capability.COHERENCE}) if quotes else frozenset(),
    )


POLICY = ConstitutionalPolicy(baseline=(Capability.GROUNDING,), deep=(Capability.COHERENCE,))


def test_verified_citation_accepts():
    lab = WiringLab([CitationCacheGate(lambda cite: record(cite), names_agree)], policy=POLICY)
    decision = lab.evaluate(claim(), CouncilWiring()).decision
    assert decision.state == DecisionState.ACCEPT
    grounding = decision.receipts[0]
    assert grounding.native_verdict == "VERIFIED"
    assert grounding.witness["cluster_id"] == 7


def test_name_mismatch_fails_closed_to_quarantine():
    """Live-run lesson 2026-07-19: Bluebook abbreviations and reversed captions
    make token-level name disagreement review signal, never refutation."""
    lab = WiringLab(
        [CitationCacheGate(lambda cite: record(cite, case_name="Doe v. Roe"), names_agree)],
        policy=POLICY,
    )
    decision = lab.evaluate(claim(), CouncilWiring()).decision
    assert decision.state == DecisionState.QUARANTINE
    assert decision.receipts[0].native_verdict == "NAME_MISMATCH"


def test_not_found_quarantines_rather_than_rejects():
    lab = WiringLab(
        [CitationCacheGate(lambda cite: record(cite, found=False, case_name=None), names_agree)],
        policy=POLICY,
    )
    decision = lab.evaluate(claim(), CouncilWiring()).decision
    assert decision.state == DecisionState.QUARANTINE
    assert decision.receipts[0].native_verdict == "NOT_FOUND"


def test_unparseable_name_fails_closed_to_quarantine():
    judged = judge_citation(None, [record()], names_agree)
    assert judged is not None
    stance, verdict, _, _ = judged
    assert stance == Stance.UNRESOLVED
    assert verdict == "UNCONFIRMED_MATCH"


def test_parallel_reporter_candidate_selected_by_party_agreement():
    collision = record(candidates=[
        {"case_name": "Doe v. Roe", "url": "a", "cluster_id": 1, "court": None, "date": None},
        {"case_name": "Smith v. Jones", "url": "b", "cluster_id": 2, "court": None, "date": None},
    ])
    judged = judge_citation("Smith v. Jones", [collision], names_agree)
    stance, verdict, _, witness = judged
    assert (stance, verdict) == (Stance.SUPPORT, "VERIFIED")
    assert witness["cluster_id"] == 2


def test_cache_miss_skips_and_adaptive_escalates_to_live_once():
    live_calls = []

    def live(cite: str) -> dict:
        live_calls.append(cite)
        return record(cite)

    lab = WiringLab(
        [CitationCacheGate(lambda cite: None, names_agree), CitationLookupGate(live, names_agree)],
        policy=POLICY,
    )
    decision = lab.evaluate(claim(), AdaptiveWiring()).decision
    assert decision.state == DecisionState.ACCEPT
    assert live_calls == ["1 U.S. 1"]
    cache_receipt = next(r for r in decision.receipts if r.engine == "citation_cache")
    assert cache_receipt.status == ReceiptStatus.SKIPPED
    assert cache_receipt.native_verdict == "CACHE_MISS"


def test_adaptive_stops_at_cache_but_council_still_pays_live():
    live_calls = []

    def live(cite: str) -> dict:
        live_calls.append(cite)
        return record(cite)

    lab = WiringLab(
        [CitationCacheGate(lambda cite: record(cite), names_agree), CitationLookupGate(live, names_agree)],
        policy=POLICY,
    )
    assert lab.evaluate(claim(), AdaptiveWiring()).decision.state == DecisionState.ACCEPT
    assert live_calls == []
    assert lab.evaluate(claim(), CouncilWiring()).decision.state == DecisionState.ACCEPT
    assert live_calls == ["1 U.S. 1"]


def test_fabricated_quote_rejects_even_when_citation_verifies():
    lab = WiringLab(
        [
            CitationCacheGate(lambda cite: record(cite), names_agree),
            QuoteAttributionGate(lambda claim, quote: (False, "quote does NOT appear in the opinion text")),
        ],
        policy=POLICY,
    )
    decision = lab.evaluate(claim(quotes=("made up words",)), SequentialWiring()).decision
    assert decision.state == DecisionState.REJECT
    quote_receipt = next(r for r in decision.receipts if r.engine == "opinion_quotes")
    assert quote_receipt.native_verdict == "QUOTE_NOT_IN_OPINION"


def test_fallback_recovers_a_primary_miss_from_the_secondary():
    """The exact endpoint misses 600 U.S. 477; search resolves Biden v. Nebraska."""
    not_found = record("600 U.S. 477", found=False, case_name=None)
    search_hit = record("600 U.S. 477", case_name="Biden v. Nebraska", cluster_id=99)
    resolver = FallbackResolver(lambda cite: not_found, lambda cite: search_hit)
    lab = WiringLab([CitationLookupGate(resolver, names_agree)], policy=POLICY)
    decision = lab.evaluate(claim(("600 U.S. 477",), "Biden v. Nebraska"), CouncilWiring()).decision
    assert decision.state == DecisionState.ACCEPT
    assert decision.receipts[0].native_verdict == "VERIFIED"
    assert resolver.fallback_calls == 1
    assert resolver.recovered == ["600 U.S. 477"]


def test_fallback_never_forces_acceptance_on_a_mismatched_fuzzy_hit():
    """Safety: a search hit whose parties disagree lands in review, not VERIFIED."""
    not_found = record("149 U.S. 698", found=False, case_name=None)
    wrong_hit = record("149 U.S. 698", case_name="Some Unrelated Modern Case", cluster_id=1)
    resolver = FallbackResolver(lambda cite: not_found, lambda cite: wrong_hit)
    lab = WiringLab([CitationLookupGate(resolver, names_agree)], policy=POLICY)
    decision = lab.evaluate(claim(("149 U.S. 698",), "Fox v. Standard Oil"), CouncilWiring()).decision
    assert decision.state == DecisionState.QUARANTINE
    assert decision.receipts[0].native_verdict == "NAME_MISMATCH"


def test_fallback_skips_the_secondary_when_primary_already_found():
    hit = record("1 U.S. 1")
    calls = []
    resolver = FallbackResolver(lambda cite: hit, lambda cite: calls.append(cite))
    assert resolver("1 U.S. 1") is hit
    assert resolver.fallback_calls == 0
    assert calls == []


def test_name_year_recovers_a_reporter_mismatched_case():
    """573 U.S. 169 misses the citation index; name+year confirms Abramski (2014)."""
    candidates = [{"case_name": "Abramski v. United States", "date": "2014-06-16", "url": "https://x/"}]
    lab = WiringLab([NameYearGate(lambda name: candidates, names_agree)], policy=POLICY)
    decision = lab.evaluate(
        claim(("573 U.S. 169",), "Abramski v. United States", year="2014"), CouncilWiring()).decision
    assert decision.state == DecisionState.ACCEPT
    assert decision.receipts[0].native_verdict == "VERIFIED_NAME_YEAR"


def test_name_agreement_without_year_match_stays_in_review():
    """Safety: name matches but the year does not — never an acceptance."""
    candidates = [{"case_name": "Abramski v. United States", "date": "1999-01-01", "url": "https://x/"}]
    lab = WiringLab([NameYearGate(lambda name: candidates, names_agree)], policy=POLICY)
    decision = lab.evaluate(
        claim(("573 U.S. 169",), "Abramski v. United States", year="2014"), CouncilWiring()).decision
    assert decision.state == DecisionState.QUARANTINE
    assert decision.receipts[0].native_verdict == "NAME_ONLY"


def test_name_year_reports_not_found_when_no_party_match():
    lab = WiringLab([NameYearGate(lambda name: [{"case_name": "Unrelated Case", "date": "2014-01-01"}], names_agree)],
                    policy=POLICY)
    decision = lab.evaluate(claim(("573 U.S. 169",), "Abramski v. United States", year="2014"), CouncilWiring()).decision
    assert decision.state == DecisionState.QUARANTINE
    assert decision.receipts[0].native_verdict == "NAME_NOT_FOUND"


def test_name_year_escalates_only_when_citation_tiers_miss():
    """Adaptive: a citation-confirmed claim never pays for the name search."""
    name_calls = []
    lab = WiringLab(
        [
            CitationCacheGate(lambda cite: record(cite), names_agree),
            NameYearGate(lambda name: name_calls.append(name) or [], names_agree),
        ],
        policy=POLICY,
    )
    decision = lab.evaluate(claim(year="2014"), AdaptiveWiring()).decision
    assert decision.state == DecisionState.ACCEPT
    assert name_calls == []


def test_uncheckable_quote_degrades_to_quarantine():
    lab = WiringLab(
        [
            CitationCacheGate(lambda cite: record(cite), names_agree),
            QuoteAttributionGate(lambda claim, quote: (None, "no opinion text access")),
        ],
        policy=POLICY,
    )
    decision = lab.evaluate(claim(quotes=("some words",)), CouncilWiring()).decision
    assert decision.state == DecisionState.QUARANTINE
    quote_receipt = next(r for r in decision.receipts if r.engine == "opinion_quotes")
    assert quote_receipt.status == ReceiptStatus.DEGRADED
