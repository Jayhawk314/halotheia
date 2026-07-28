# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""CourtListener retrieval client (Free Law Project). stdlib urllib only.

Two tiers, matching what the API actually permits (verified 2026-07-17):
  - Exact, batched citation verification: authenticated citation-lookup endpoint.
  - Compatibility lookup: anonymous search, accepted only with a party-name match.
  - Full opinion text (needed for quote checking): requires a free CourtListener
    account token, read from the ALETHEIA_COURTLISTENER_TOKEN env var.

The transport is injectable so tests never touch the network. The default transport
is polite: identifies itself and pauses between calls.
"""

from __future__ import annotations

import json
import os
import re
import time
import urllib.parse
import urllib.request
from dataclasses import dataclass

BASE = "https://www.courtlistener.com/api/rest/v4"
TOKEN_ENV = "ALETHEIA_COURTLISTENER_TOKEN"
PAUSE_S = 1.5  # live run 2026-07-17 hit HTTP 429 at 0.7s; be politer
USER_AGENT = "aletheia-law/0.1 (citation standing; github James Hawkins)"
MAX_LOOKUP_BATCH = 10


@dataclass(frozen=True)
class LookupCandidate:
    case_name: str | None
    url: str | None
    cluster_id: int | None
    court: str | None
    date: str | None
    canonical_cites: tuple[str, ...] = ()


@dataclass(frozen=True)
class Lookup:
    """What the database says about one citation."""
    cite: str
    found: bool
    case_name: str | None
    url: str | None            # canonical CourtListener URL (the access locator)
    cluster_id: int | None
    court: str | None
    date: str | None
    hits: int
    candidates: tuple[LookupCandidate, ...] = ()
    note: str = ""
    canonical_cites: tuple[str, ...] = ()


def _citation_key(cite: str) -> str:
    """Punctuation-insensitive identity for a complete reporter citation."""
    return re.sub(r"[^a-z0-9]", "", cite.lower())


def _default_transport(url: str, headers: dict, data: bytes | None = None) -> tuple[int, bytes]:
    """Polite and patient: pauses between calls, retries transient failures,
    and backs off hard on 429 before giving up."""
    last: tuple[int, bytes] = (0, b"")
    for attempt in range(3):
        time.sleep(PAUSE_S if attempt == 0 else 8.0 * attempt)
        req = urllib.request.Request(url, headers=headers, data=data)
        try:
            with urllib.request.urlopen(req, timeout=45) as r:
                return r.getcode(), r.read()
        except urllib.error.HTTPError as e:
            last = (e.code, e.read())
            if e.code != 429:  # only rate limits are worth retrying
                return last
        except (TimeoutError, OSError):
            last = (0, b"")
    return last


class CourtListener:
    def __init__(self, token: str | None = None, transport=None):
        self.token = token if token is not None else os.environ.get(TOKEN_ENV)
        self.transport = transport or _default_transport
        self._lookup_cache: dict[str, Lookup] = {}

    def _request(self, url: str, auth: bool = False,
                 data: bytes | None = None) -> tuple[int, object | None]:
        headers = {"User-Agent": USER_AGENT}
        if auth:
            if not self.token:
                return 401, None
            headers["Authorization"] = f"Token {self.token}"
        if data is not None:
            headers['Content-Type'] = 'application/x-www-form-urlencoded'
        status, body = self.transport(url, headers, data)
        try:
            return status, json.loads(body) if body else None
        except json.JSONDecodeError:
            return status, None

    def _get(self, url: str, auth: bool = False) -> tuple[int, object | None]:
        return self._request(url, auth=auth)

    @staticmethod
    def _candidate(item: dict) -> LookupCandidate:
        absolute = item.get('absolute_url')
        url = 'https://www.courtlistener.com' + absolute if absolute else None
        canonical_cites = tuple(
            f"{cite.get('volume')} {cite.get('reporter')} {cite.get('page')}"
            for cite in item.get('citations', ())
            if cite.get('volume') and cite.get('reporter') and cite.get('page')
        )
        return LookupCandidate(
            case_name=item.get('case_name') or item.get('caseName'),
            url=url,
            cluster_id=item.get('id') or item.get('cluster_id'),
            court=item.get('court') or item.get('court_id'),
            date=item.get('date_filed') or item.get('dateFiled'),
            canonical_cites=canonical_cites,
        )

    @staticmethod
    def _from_candidates(cite: str, candidates: list[LookupCandidate],
                         note: str = '') -> Lookup:
        if not candidates:
            return Lookup(cite, False, None, None, None, None, None, 0,
                          note=note)
        first = candidates[0]
        return Lookup(
            cite, True, first.case_name, first.url, first.cluster_id,
            first.court, first.date, len(candidates),
            candidates=tuple(candidates), note=note,
            canonical_cites=first.canonical_cites,
        )

    def lookup_many(self, cites: list[str]) -> dict[str, Lookup]:
        '''Verify citations in bounded batches that keep API responses tractable.'''
        missing = list(dict.fromkeys(cite for cite in cites
                                     if cite not in self._lookup_cache))
        for start in range(0, len(missing), MAX_LOOKUP_BATCH):
            self._lookup_cache.update(
                self._lookup_batch(missing[start:start + MAX_LOOKUP_BATCH]))
        return {cite: self._lookup_cache[cite] for cite in cites}

    def _lookup_batch(self, cites: list[str]) -> dict[str, Lookup]:
        if not cites:
            return {}
        data = urllib.parse.urlencode({'text': '; '.join(cites)}).encode('utf-8')
        status, payload = self._request(
            f'{BASE}/citation-lookup/', auth=True, data=data)
        if status != 200 or not isinstance(payload, list):
            note = f'exact citation lookup unavailable (HTTP {status})'
            return {cite: Lookup(cite, False, None, None, None, None, None, 0,
                                 note=note) for cite in cites}
        results = {}
        for cite in cites:
            match = next((item for item in payload
                          if cite in item.get('normalized_citations', ())
                          or item.get('citation') == cite), None)
            if match is None:
                results[cite] = Lookup(
                    cite, False, None, None, None, None, None, 0,
                    note='exact citation lookup returned no matching citation')
            elif match.get('status') != 200:
                results[cite] = Lookup(
                    cite, False, None, None, None, None, None, 0,
                    note=match.get('error_message') or 'citation not found')
            else:
                candidates = [self._candidate(item)
                              for item in match.get('clusters', ())]
                requested = _citation_key(cite)
                exact = [candidate for candidate in candidates
                         if requested in {
                             _citation_key(canonical)
                             for canonical in candidate.canonical_cites
                         }]
                if candidates and not exact:
                    canonical = tuple(dict.fromkeys(
                        value for candidate in candidates
                        for value in candidate.canonical_cites))
                    detail = ', '.join(canonical) if canonical else 'not supplied'
                    results[cite] = Lookup(
                        cite, False, None, None, None, None, None, 0,
                        candidates=tuple(candidates),
                        note=(f'opinion resolved, but {cite} is not a canonical '
                              f'citation (canonical: {detail})'),
                    )
                    continue
                note = 'exact citation lookup'
                if len(exact) > 1:
                    note += f'; {len(exact)} matching opinions'
                results[cite] = self._from_candidates(cite, exact, note)
        return results

    def lookup(self, cite: str) -> Lookup:
        """Does an opinion exist under this citation? Anonymous-tier check."""
        q = urllib.parse.urlencode({"type": "o", "citation": cite})
        status, data = self._get(f"{BASE}/search/?{q}")
        if status != 200 or data is None:
            return Lookup(cite, False, None, None, None, None, None, 0,
                          note=f"lookup unavailable (HTTP {status})")
        count = data.get("count", 0)
        if not count:
            return Lookup(cite, False, None, None, None, None, None, 0)
        top = data["results"][0]
        url = ("https://www.courtlistener.com" + top["absolute_url"]) if top.get("absolute_url") else None
        return Lookup(
            cite, True, top.get("caseName"), url, top.get("cluster_id"),
            top.get("court"), top.get("dateFiled"), count,
            note="" if count == 1 else f"{count} results; using the first",
        )

    def opinion_text(self, cluster_id: int) -> tuple[str | None, str]:
        """Full opinion text for quote checking. Token tier; honest refusal without one."""
        if not self.token:
            return None, f"opinion text requires a free CourtListener token ({TOKEN_ENV} not set)"
        status, data = self._get(f"{BASE}/opinions/?cluster={cluster_id}", auth=True)
        if status != 200 or not data or not data.get("results"):
            return None, f"opinion text unavailable (HTTP {status})"
        for op in data["results"]:
            text = op.get("plain_text") or ""
            if text.strip():
                return text, ""
        return None, "opinion record has no plain text"
