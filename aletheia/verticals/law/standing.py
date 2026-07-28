# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""The standing pipeline: brief text -> judged authorities -> composed standing.

Verdicts come only from aletheia.judge; this module's job is to turn retrieval
into honest ledger access events and claims. The three failure classes map onto
the grammar without new vocabulary:

  - citation resolves, names agree      -> access recorded, hashes match -> AGREE
  - citation resolves to a DIFFERENT
    case (real cite, wrong name)        -> access hash is the actual case, evidence
                                           hash is the brief's -> stale -> NOT_ASSESSED
  - citation resolves to nothing        -> no access event -> NOT_ASSESSED
  - quote absent from the opinion text  -> evidence hash mismatch -> NOT_ASSESSED
  - no token for opinion text           -> no access event; refusal, never a skip
"""

from __future__ import annotations

import re
from dataclasses import dataclass, replace

from aletheia import Evidence, compose, hash_content, judge_and_record, new_claim
from aletheia.algebra import Composition

from .citations import Authority, extract_authorities
from .retrieval import CourtListener, Lookup

# Tokens too generic to identify a case on their own.
GENERIC = frozenset(
    "v in re of the a an and inc co corp corporation ltd llc lp no et al estate "
    "matter ex parte state people commonwealth city county".split())

# These can support a two-sided match, but cannot make a match distinctive by
# themselves. This keeps "United States v. Nixon" from agreeing with every caption
# containing "United States" while still permitting "U.S. v. Va.".
NON_DISTINCTIVE = frozenset(
    "united states government department agency service services governor attorney "
    "general administration bureau commission board".split())

# Conservative expansions for variants observed in the measured brief corpus. They
# run before punctuation is stripped, and only whole abbreviations are expanded.
ALIASES = (
    (r"(?<!\w)d\.?\s*h\.?\s*s\.?(?!\w)", "department of homeland security"),
    (r"(?<!\w)i\.?\s*n\.?\s*s\.?(?!\w)",
     "immigration naturalization service"),
    (r"(?<!\w)u\.?\s*s\.?(?!\w)", "united states"),
    (r"\batt['’]?y\.?\s+gen\.?(?!\w)", "attorney general"),
    (r"\bgov\.?(?!\w)", "governor"),
    (r"\bmetro\.?(?!\w)", "metropolitan"),
    (r"\beduc\.?(?!\w)", "educational"),
    (r"\benters\.?(?!\w)", "enterprises"),
    (r"\buniv\.?(?!\w)", "university"),
    (r"(?<!\w)n\.?\s*j\.?(?!\w)", "new jersey"),
    (r"\bva\.?(?!\w)", "virginia"),
    (r"\bcal\.?(?!\w)", "california"),
)


def _canonical(name: str) -> str:
    canonical = name.lower()
    for pattern, replacement in ALIASES:
        canonical = re.sub(pattern, replacement, canonical, flags=re.IGNORECASE)
    return canonical


def _tokens(name: str) -> set[str]:
    return {t for t in re.sub(r"[^a-z0-9 ]", " ", _canonical(name)).split()
            if t not in GENERIC and len(t) > 1}


def _sides(name: str) -> tuple[set[str], set[str]]:
    parts = re.split(r"\sv\.?\s", name, maxsplit=1)
    if len(parts) == 2:
        return _tokens(parts[0]), _tokens(parts[1])
    return _tokens(name), set()


def _edit_distance_at_most_one(a: str, b: str) -> bool:
    """True only for a single insertion, deletion, or substitution."""
    if a == b:
        return True
    if abs(len(a) - len(b)) > 1:
        return False
    if len(a) > len(b):
        a, b = b, a
    if len(a) == len(b):
        return sum(x != y for x, y in zip(a, b)) == 1
    i = j = differences = 0
    while i < len(a) and j < len(b):
        if a[i] == b[j]:
            i += 1
            j += 1
        else:
            differences += 1
            j += 1
            if differences > 1:
                return False
    return True


def _side_agrees(mine: set[str], theirs: set[str]) -> tuple[bool, bool]:
    """Return (any match, any distinctive match) for one caption side."""
    exact = mine & theirs
    distinctive = exact - NON_DISTINCTIVE
    if exact:
        return True, bool(distinctive)
    # Typographic tolerance is deliberately tiny and restricted to substantial,
    # distinctive words (Kelly/Kelley), never generic party words or acronyms.
    for left in mine - NON_DISTINCTIVE:
        for right in theirs - NON_DISTINCTIVE:
            if (len(left) >= 5 and len(right) >= 5 and left[0] == right[0]
                    and _edit_distance_at_most_one(left, right)):
                return True, True
    return False, False


def _orientation_agrees(
    mine: tuple[set[str], set[str]],
    theirs: tuple[set[str], set[str]],
) -> bool:
    checks = [_side_agrees(left, right) for left, right in zip(mine, theirs)]
    return all(matched for matched, _ in checks) and any(
        distinctive for _, distinctive in checks)


def names_agree(brief_name: str | None, db_name: str | None) -> bool | None:
    """Party-by-party comparison: plaintiff side must overlap plaintiff side, and
    defendant side defendant side. (Whole-name overlap once matched 'Miller v.
    United Airlines' to 'Dickey v. United States' on the token 'united' — live-run
    lesson, 2026-07-17.) None = could not check; the pipeline fails closed on None."""
    if not brief_name or not db_name:
        return None
    mine, theirs = _sides(brief_name), _sides(db_name)
    if not all(mine) or not all(theirs):
        return None
    if _orientation_agrees(mine, theirs):
        return True
    # Criminal captions and historical reporter captions sometimes reverse the
    # parties. Both sides must still agree; reversal is not whole-name fuzziness.
    if _orientation_agrees(mine, (theirs[1], theirs[0])):
        return True
    return False


def _select_candidate(lookup: Lookup, brief_name: str | None) -> Lookup:
    '''Prefer the exact-citation candidate whose parties match the brief.'''
    if not lookup.found or len(lookup.candidates) < 2:
        return lookup
    selected = next((candidate for candidate in lookup.candidates
                     if names_agree(brief_name, candidate.case_name) is True), None)
    if selected is None:
        return lookup
    return replace(
        lookup, case_name=selected.case_name, url=selected.url,
        cluster_id=selected.cluster_id, court=selected.court, date=selected.date,
        canonical_cites=selected.canonical_cites,
        note=lookup.note + '; selected by party-name agreement',
    )


def _norm_quote(s: str) -> str:
    s = s.replace("“", '"').replace("”", '"').replace("’", "'")
    return " ".join(re.sub(r"[^a-z0-9' ]", " ", s.lower()).split())


@dataclass(frozen=True)
class QuoteCheck:
    quote: str
    ok: bool | None      # None = could not check (no opinion text)
    why: str


@dataclass(frozen=True)
class AuthorityStanding:
    authority: Authority
    lookup: Lookup
    status: str
    plain: str
    name_match: bool | None
    quote_checks: tuple[QuoteCheck, ...]
    composition: Composition


def _judge_authority(auth: Authority, lookup: Lookup, name_match, ledger):
    """Build the citation claim so the deterministic judge lands the right verdict.

    FAIL-CLOSED: an authority verifies only when the resolution is affirmatively
    confirmed — citation found AND the brief's case name agrees. A resolution that
    cannot be name-checked (unparseable name, ambiguous hits) is NOT acceptance;
    live-run 2026-07-17 showed parallel-reporter collisions handing back the wrong
    case, which the old fail-open rule would have stamped VERIFIED.
    """
    primary = auth.cites[0]
    if lookup.found and name_match is True:
        actual = hash_content((lookup.case_name or "") + "|" + primary)
        ledger.record_access("url", lookup.url, content_hash=actual)
        evidence = Evidence("url", lookup.url, content_hash=actual)
    elif lookup.found and name_match is False:  # real citation, different case: stale path
        actual = hash_content((lookup.case_name or "") + "|" + primary)
        ledger.record_access("url", lookup.url, content_hash=actual)
        evidence = Evidence("url", lookup.url,
                            content_hash=hash_content((auth.case_name or "") + "|" + primary))
    elif lookup.found:  # unconfirmable: no access is recorded, nothing was confirmed
        evidence = Evidence("url", lookup.url)
    else:
        evidence = Evidence("url", "caselaw://" + re.sub(r"[^a-z0-9]+", "-", primary.lower()))
    claim = new_claim(
        "model", auth.context, subject=auth.case_name or primary,
        relation="cited_as", obj=primary, confidence_word="confident",
        evidence=(evidence,),
    )
    ledger.record_claim(claim)
    return claim, judge_and_record(claim, ledger)


def _check_quotes(auth: Authority, lookup: Lookup, client: CourtListener, ledger):
    """One claim per substantial quotation, judged against the retrieved text."""
    if not auth.quotes:
        return [], []
    text, refusal = (None, "authority itself did not verify") if not lookup.found \
        else client.opinion_text(lookup.cluster_id)
    locator = (lookup.url or "caselaw://unresolved") + "#text"
    text_hash = None
    if text:
        text_hash = hash_content(_norm_quote(text))
        ledger.record_access("url", locator, content_hash=text_hash)

    checks, judged = [], []
    for quote in auth.quotes:
        if text is None:
            evidence = Evidence("url", locator)  # no access event -> refusal
            checks.append(QuoteCheck(quote, None, refusal))
        elif _norm_quote(quote) in _norm_quote(text):
            evidence = Evidence("url", locator, content_hash=text_hash)
            checks.append(QuoteCheck(quote, True, "quote appears in the opinion text"))
        else:
            evidence = Evidence("url", locator, content_hash=hash_content(quote))
            checks.append(QuoteCheck(quote, False, "quote does NOT appear in the opinion text"))
        claim = new_claim("model", f'quoted from {auth.cites[0]}: "{quote[:80]}"',
                          subject=auth.case_name or auth.cites[0], relation="quotes",
                          obj=quote[:120], confidence_word="confident",
                          evidence=(evidence,))
        ledger.record_claim(claim)
        judged.append((claim, judge_and_record(claim, ledger)))
    return checks, judged


def check_brief(text: str, ledger, client: CourtListener,
                check_quotes: bool = True):
    """Returns (cleaned_text, [AuthorityStanding], overall Composition)."""
    cleaned, authorities = extract_authorities(text)
    exact = client.lookup_many(
        list(dict.fromkeys(cite for auth in authorities for cite in auth.cites))
    ) if client.token else {}
    results: list[AuthorityStanding] = []
    for auth in authorities:
        lookup = None
        best = None
        for cite in auth.cites:  # a parallel cite may resolve when the primary doesn't
            raw = exact[cite] if client.token else client.lookup(cite)
            candidate = _select_candidate(raw, auth.case_name)
            if best is None or (candidate.found and not best.found):
                best = candidate
            if candidate.found and names_agree(auth.case_name, candidate.case_name) is True:
                lookup = candidate
                break
        lookup = lookup or best
        name_match = names_agree(auth.case_name, lookup.case_name) if lookup.found else None
        claim, verdict = _judge_authority(auth, lookup, name_match, ledger)
        quote_checks, quote_claims = _check_quotes(auth, lookup, client, ledger) \
            if check_quotes else ([], [])
        composition = compose([(claim, verdict)] + quote_claims,
                              conclusion_text=f"authority {auth.cites[0]} as relied on")
        results.append(AuthorityStanding(
            authority=auth, lookup=lookup, status=composition.status,
            plain=verdict.plain(), name_match=name_match,
            quote_checks=tuple(quote_checks), composition=composition,
        ))
    overall = compose([r.composition for r in results],
                      conclusion_text="every authority in this document, as relied on") \
        if results else None
    return cleaned, results, overall
