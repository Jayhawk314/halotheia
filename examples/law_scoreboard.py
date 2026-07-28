# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""Halotheia's first real scoreboard: four wirings judge the citations of five
hash-pinned appellate briefs, with aletheia's law vertical as the engines.

The live CourtListener cost is paid once, in an explicit harvest pass that
fills a write-through cache; the wirings are then compared cache-warm, with
each wiring's *would-be* live lookups counted. That keeps the comparison fair
(no wiring benefits from running first) and keeps reruns offline.

Usage, from the halotheia repo root (Python 3.10+, sibling ..\\aletheia
checkout; a CourtListener token enables exact batched lookup):

    python -m examples.law_scoreboard --download            # first run
    python -m examples.law_scoreboard                       # cached rerun
    python -m examples.law_scoreboard --quotes              # + tier-2 quote checks

Outputs: benchmarks/law/scoreboard.json, benchmarks/law/citation_cache.json.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import sys
import tempfile
import time
from collections import Counter
from dataclasses import asdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
# aletheia is vendored in-repo (ROOT / "aletheia"); fall back to the old sibling
# checkout (ROOT.parent / "aletheia") only if the in-repo copy is absent.
ALETHEIA_ROOT = ROOT / "aletheia" if (ROOT / "aletheia").is_dir() else ROOT.parent / "aletheia"
for _path in (str(ALETHEIA_ROOT), str(ROOT)):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from halotheia import ClaimEnvelope, EvidenceRef, WiringLab
from halotheia.benchmark import Scenario, benchmark
from halotheia.contracts import Capability, DecisionState
from halotheia.law_gates import (
    CitationCacheGate,
    CitationLookupGate,
    NameYearGate,
    QuoteAttributionGate,
)
from halotheia.objectives import EXPLORATION_FIRST, SAFETY_FIRST
from halotheia.policy import ConstitutionalPolicy
from halotheia.wirings import AdaptiveWiring, AdversarialWiring, CouncilWiring, SequentialWiring

from verticals.law.citations import extract_authorities
from verticals.law.retrieval import BASE, CourtListener
from verticals.law.standing import _norm_quote, names_agree  # noqa: F401 - _norm_quote is the vertical's own normalizer

import re
import urllib.parse


def load_corpus_module():
    spec = importlib.util.spec_from_file_location(
        "aletheia_benchmark_law", ALETHEIA_ROOT / "scripts" / "benchmark_law.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module  # dataclasses resolve cls.__module__ here
    spec.loader.exec_module(module)
    return module


class RecordSource:
    """Cache-backed record source that counts would-be live lookups. When a
    search-fallback cache is supplied, the tier-1 lookup consults it for any
    citation the exact endpoint missed (Option 0)."""

    def __init__(self, cache: dict[str, dict], search_cache: dict[str, dict] | None = None) -> None:
        self.cache = cache
        self.search_cache = search_cache
        self.live_calls = 0
        self.recovered: set[str] = set()

    def cached(self, cite: str) -> dict | None:
        return self.cache.get(cite)

    def live(self, cite: str) -> dict:
        self.live_calls += 1
        record = self.cache.get(cite)
        if record is not None and record.get("found"):
            return record
        if self.search_cache is not None:
            alternate = self.search_cache.get(cite)
            if alternate is not None and alternate.get("found"):
                self.recovered.add(cite)
                return alternate
        return record or {
            "cite": cite, "found": False, "case_name": None, "url": None,
            "cluster_id": None, "hits": 0, "note": "not harvested", "candidates": [],
        }


def harvest(client: CourtListener, cites: list[str], cache: dict[str, dict]) -> tuple[float, int]:
    missing = [cite for cite in cites if cite not in cache]
    if not missing:
        return 0.0, 0
    started = time.perf_counter()
    if client.token:
        lookups = client.lookup_many(missing)
    else:
        lookups = {cite: client.lookup(cite) for cite in missing}
    for cite in missing:
        lookup = lookups.get(cite)
        if lookup is not None:
            cache[cite] = asdict(lookup)
    return time.perf_counter() - started, len(missing)


def harvest_search(client: CourtListener, cites: list[str], search_cache: dict[str, dict]) -> tuple[float, int]:
    """Option 0: consult the fuzzy search endpoint for the citations the exact
    endpoint missed. Same database, different query; recovers cases the exact
    citation-lookup does not resolve (live-run 2026-07-20)."""
    missing = [cite for cite in cites if cite not in search_cache]
    if not missing:
        return 0.0, 0
    started = time.perf_counter()
    for cite in missing:
        record = asdict(client.lookup(cite))
        record["note"] = "search-endpoint fallback: " + (record.get("note") or "")
        search_cache[cite] = record
    return time.perf_counter() - started, len(missing)


def search_by_name(client: CourtListener, name: str) -> list[dict]:
    """All opinion candidates for a party-name query: case name + filing date."""
    q = urllib.parse.urlencode({"type": "o", "q": f'"{name}"'})
    status, data = client._get(f"{BASE}/search/?{q}")
    if status != 200 or not data:
        return []
    return [{"case_name": r.get("caseName"), "date": r.get("dateFiled"),
             "url": ("https://www.courtlistener.com" + r["absolute_url"]) if r.get("absolute_url") else None}
            for r in data.get("results", [])]


def harvest_names(client: CourtListener, names: list[str], name_cache: dict[str, list]) -> tuple[float, int]:
    """Option: name-search harvest for the authorities the citation tiers missed."""
    missing = [name for name in names if name and name not in name_cache]
    if not missing:
        return 0.0, 0
    started = time.perf_counter()
    for name in missing:
        name_cache[name] = search_by_name(client, name)
    return time.perf_counter() - started, len(missing)


_YEAR = re.compile(r"\((\d{4})\)")


def brief_year(context: str) -> str | None:
    years = _YEAR.findall(context or "")
    return years[-1] if years else None


def make_quote_checker(client: CourtListener, source: RecordSource, opinions_dir: Path):
    """Resolve the authority via the cache, fetch (and disk-cache) the
    normalized opinion text, and test quote presence with the vertical's own
    normalizer. Returns None (uncheckable) rather than guessing."""
    opinions_dir.mkdir(parents=True, exist_ok=True)

    def check(claim: ClaimEnvelope, quote: str) -> tuple[bool | None, str]:
        cluster_id = None
        for cite in claim.context.get("cites", ()):  # first resolved cite wins
            record = source.cached(cite)
            if record and record.get("found") and record.get("cluster_id"):
                cluster_id = record["cluster_id"]
                break
        if cluster_id is None:
            return None, "authority itself did not verify"
        path = opinions_dir / f"{cluster_id}.txt"
        if path.exists():
            text = path.read_text(encoding="utf-8")
        else:
            raw, refusal = client.opinion_text(cluster_id)
            if raw is None:
                return None, refusal
            text = _norm_quote(raw)
            path.write_text(text, encoding="utf-8")
        if _norm_quote(quote) in text:
            return True, "quote appears in the opinion text"
        return False, "quote does NOT appear in the opinion text"

    return check


def build_claims(specs, briefs, check_quotes: bool):
    """One ClaimEnvelope per extracted authority; sentinel authorities (the
    corpus's human-curated regression targets) become expected-ACCEPT scenarios."""
    module = briefs["module"]
    claims, scenarios = [], []
    for spec, authorities in briefs["extracted"]:
        for index, authority in enumerate(authorities):
            primary = authority.cites[0]
            requested = frozenset({Capability.COHERENCE}) if (check_quotes and authority.quotes) else frozenset()
            claim = ClaimEnvelope.create(
                text=f"{authority.case_name or primary} is correctly cited as {primary}",
                subject=authority.case_name,
                relation="cited_as",
                obj=primary,
                proposer=spec.id,
                confidence=0.8,
                evidence=(EvidenceRef.from_content(
                    "brief", f"{spec.id}:{authority.span[0]}-{authority.span[1]}", authority.context),),
                requested=requested,
                context={
                    "cites": list(authority.cites),
                    "case_name": authority.case_name,
                    "quotes": list(authority.quotes),
                    "year": brief_year(authority.context),
                    "brief": spec.id,
                },
            )
            claims.append(claim)
            if any(module.authority_matches(expected, authority) for expected in spec.expected):
                scenarios.append(Scenario(
                    name=f"{spec.id}:{index}:{primary}", claim=claim, expected=DecisionState.ACCEPT))
    return claims, scenarios


REVIEW_PRIORITY = ("QUOTE_NOT_IN_OPINION", "NAME_MISMATCH", "UNCHECKABLE",
                   "NAME_ONLY", "UNCONFIRMED_MATCH", "NAME_NOT_FOUND",
                   "NOT_FOUND", "LOOKUP_UNAVAILABLE", "CACHE_MISS")


def review_reason(decision) -> str:
    verdicts = {receipt.native_verdict for receipt in decision.receipts}
    for verdict in REVIEW_PRIORITY:
        if verdict in verdicts:
            return verdict
    return "OTHER"


def main() -> None:
    parser = argparse.ArgumentParser(prog="law_scoreboard")
    parser.add_argument("--pdf-dir", type=Path,
                        default=Path(tempfile.gettempdir()) / "aletheia-law-benchmark")
    parser.add_argument("--download", action="store_true")
    parser.add_argument("--quotes", action="store_true",
                        help="enable the tier-2 quote-attribution gate (needs a token)")
    parser.add_argument("--fallback", action="store_true",
                        help="Option 0: recover exact-endpoint misses via the search endpoint")
    parser.add_argument("--name-year", dest="name_year", action="store_true",
                        help="add the name+year gate: recover reporter-mismatched cases by party name + decision year")
    parser.add_argument("--out", type=Path, default=ROOT / "benchmarks" / "law")
    args = parser.parse_args()

    module = load_corpus_module()
    specs = module.load_corpus()
    args.out.mkdir(parents=True, exist_ok=True)
    cache_path = args.out / "citation_cache.json"
    cache: dict[str, dict] = json.loads(cache_path.read_text(encoding="utf-8")) if cache_path.exists() else {}

    extracted = []
    for spec in specs:
        path = module.acquire(spec, args.pdf_dir, args.download)
        body = module.selected_text(module.pdf_pages(path), spec.body_pages)
        _, authorities = extract_authorities(body)
        extracted.append((spec, authorities))
        print(f"{spec.id}: {len(authorities)} authorities extracted")

    unique_cites = list(dict.fromkeys(
        cite for _, authorities in extracted for authority in authorities for cite in authority.cites))
    client = CourtListener()
    if not client.token:
        print("note: no CourtListener token; harvest will use the slow anonymous path")
    harvest_seconds, harvested = harvest(client, unique_cites, cache)
    cache_path.write_text(json.dumps(cache, indent=1, sort_keys=True), encoding="utf-8")
    print(f"harvest: {harvested} new lookups of {len(unique_cites)} unique cites "
          f"in {harvest_seconds:.1f}s (cache: {cache_path.name})")

    search_cache: dict[str, dict] | None = None
    fallback_summary = None
    if args.fallback:
        search_path = args.out / "citation_search_cache.json"
        search_cache = json.loads(search_path.read_text(encoding="utf-8")) if search_path.exists() else {}
        exact_misses = [cite for cite in unique_cites if not cache.get(cite, {}).get("found")]
        fb_seconds, fb_new = harvest_search(client, exact_misses, search_cache)
        search_path.write_text(json.dumps(search_cache, indent=1, sort_keys=True), encoding="utf-8")
        recovered = [c for c in exact_misses if search_cache.get(c, {}).get("found")]
        fallback_summary = {
            "exact_misses": len(exact_misses),
            "new_search_lookups": fb_new,
            "seconds": round(fb_seconds, 1),
            "recovered_by_search": len(recovered),
            "still_unresolved": len(exact_misses) - len(recovered),
        }
        print(f"fallback: search endpoint recovered {len(recovered)}/{len(exact_misses)} "
              f"exact-endpoint misses in {fb_seconds:.1f}s (cache: {search_path.name})")

    name_year_summary = None
    name_cache: dict[str, list] = {}
    if args.name_year:
        def cite_confirmed(authority) -> bool:
            for c in authority.cites:
                if cache.get(c, {}).get("found") and names_agree(authority.case_name, cache[c].get("case_name")) is True:
                    return True
                if search_cache and search_cache.get(c, {}).get("found") \
                        and names_agree(authority.case_name, search_cache[c].get("case_name")) is True:
                    return True
            return False

        review_names = list(dict.fromkeys(
            authority.case_name
            for _, authorities in extracted for authority in authorities
            if authority.case_name and not cite_confirmed(authority)))
        name_path = args.out / "name_search_cache.json"
        name_cache = json.loads(name_path.read_text(encoding="utf-8")) if name_path.exists() else {}
        ny_seconds, ny_new = harvest_names(client, review_names, name_cache)
        name_path.write_text(json.dumps(name_cache, indent=1, sort_keys=True), encoding="utf-8")
        name_year_summary = {
            "review_names_searched": len(review_names),
            "new_name_lookups": ny_new,
            "seconds": round(ny_seconds, 1),
        }
        print(f"name+year: searched {len(review_names)} review-pile party names "
              f"({ny_new} new) in {ny_seconds:.1f}s (cache: {name_path.name})")

    source = RecordSource(cache, search_cache)
    gates = [
        CitationCacheGate(source.cached, names_agree, engine_version="citation_cache/1"),
        CitationLookupGate(source.live, names_agree, engine_version="courtlistener/v4"),
    ]
    if args.name_year:
        gates.append(NameYearGate(
            lambda name: name_cache.get(name, []), names_agree, engine_version="courtlistener/v4-namesearch"))
    if args.quotes:
        gates.append(QuoteAttributionGate(
            make_quote_checker(client, source, args.out / "opinions"), engine_version="courtlistener/v4"))
    policy = ConstitutionalPolicy(baseline=(Capability.GROUNDING,), deep=(Capability.COHERENCE,))
    lab = WiringLab(gates, policy=policy)

    claims, scenarios = build_claims(specs, {"module": module, "extracted": extracted}, args.quotes)
    print(f"population: {len(claims)} authority claims, {len(scenarios)} sentinel scenarios\n")

    wirings = [SequentialWiring(), CouncilWiring(), AdaptiveWiring(), AdversarialWiring()]
    population = {}
    for wiring in wirings:
        source.live_calls = 0
        started = time.perf_counter()
        states: Counter[str] = Counter()
        reasons: Counter[str] = Counter()
        per_brief: dict[str, Counter] = {}
        receipts_total = 0
        for claim in claims:
            decision = lab.evaluate(claim, wiring).decision
            states[decision.state.value] += 1
            receipts_total += len(decision.receipts)
            per_brief.setdefault(claim.proposer, Counter())[decision.state.value] += 1
            if decision.state != DecisionState.ACCEPT:
                reasons[review_reason(decision)] += 1
        total = len(claims)
        population[wiring.name] = {
            "accepted": states["accept"],
            "quarantined": states["quarantine"],
            "rejected": states["reject"],
            "review_rate": round((total - states["accept"]) / total, 4) if total else None,
            "review_reasons": dict(reasons.most_common()),
            "receipts": receipts_total,
            "would_be_live_lookups": source.live_calls,
            "wall_seconds": round(time.perf_counter() - started, 3),
            "per_brief": {brief: dict(counts) for brief, counts in sorted(per_brief.items())},
        }

    report = benchmark(lab, scenarios, wirings, [SAFETY_FIRST, EXPLORATION_FIRST])
    sentinels = {
        name: {
            "scenarios": score.scenarios,
            "accepted_as_expected": score.exact,
            "recall_of_known_good": round(score.exact / score.scenarios, 4) if score.scenarios else None,
            "quarantined": score.quarantined,
            "rejected": score.rejected,
            "mean_receipt_fraction": round(score.mean_receipt_fraction, 4),
            "objectives": {key: round(value, 2) for key, value in score.objective_scores.items()},
        }
        for name, score in report.scores.items()
    }

    scoreboard = {
        "protocol": {
            "corpus": "five hash-pinned born-digital appellate briefs (aletheia benchmarks/law)",
            "engines": "aletheia law vertical via injected halotheia gates",
            "tiers": "0 citation_cache / 1 courtlistener lookup"
                     + (" + search fallback" if args.fallback else "")
                     + (" / 2 name+year" if args.name_year else "")
                     + (" / 2 opinion quotes" if args.quotes else ""),
            "comparison": "cache-warm after one explicit harvest pass; per-wiring live cost is counted, not re-paid",
            "sentinel_warning": "sentinels are human-curated regression targets, not an unbiased recall sample",
            "name_mismatch_policy": "party-name disagreement fails closed to NAME_MISMATCH quarantine "
                                    "(live-run 2026-07-19: abbreviated/reversed captions made all five "
                                    "would-be contradictions false)",
        },
        "harvest": {
            "unique_cites": len(unique_cites),
            "new_lookups": harvested,
            "seconds": round(harvest_seconds, 1),
            "token": bool(client.token),
        },
        "fallback": fallback_summary,
        "name_year": name_year_summary,
        "population": population,
        "sentinels": sentinels,
    }
    out_path = args.out / "scoreboard.json"
    out_path.write_text(json.dumps(scoreboard, indent=1), encoding="utf-8")

    print(f"{'wiring':<12} {'accept':>7} {'quarant':>8} {'reject':>7} {'review%':>8} "
          f"{'live-lkps':>10} {'receipts':>9} {'sent-recall':>12}")
    for wiring in wirings:
        pop = population[wiring.name]
        sent = sentinels[wiring.name]
        print(f"{wiring.name:<12} {pop['accepted']:>7} {pop['quarantined']:>8} {pop['rejected']:>7} "
              f"{100 * pop['review_rate']:>7.1f}% {pop['would_be_live_lookups']:>10} "
              f"{pop['receipts']:>9} {sent['recall_of_known_good']:>12}")
    print(f"\nreview reasons (council): {population['council']['review_reasons']}")
    print(f"scoreboard: {out_path}")


if __name__ == "__main__":
    main()
