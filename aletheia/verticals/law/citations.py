# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""Citation extraction for briefs, on eyecite (Free Law Project).

eyecite replaces the v1 regex from examples/law_extract_brief.py — professional-grade
parsing (reporter variants, In re forms) instead of our toy. We keep only what the
standing pipeline needs: full case citations, adjacent parallel cites merged into one
authority, and the quoted passages attributed to each authority.

v1 scope, stated honestly: short cites, id., and supra are extracted by eyecite but
NOT resolved to their antecedents here — each authority is judged on its full citation.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from eyecite import clean_text, get_citations
from eyecite.models import FullCaseCitation

# Parallel cites separated by less than this many chars merge into one authority.
ADJACENT = 30
# Quoted passages shorter than this are terms of art, not quotations to verify.
MIN_QUOTE = 30
MAX_QUOTE_DISTANCE = 500
MAX_CAPTION_DISTANCE = 240
LEADING_PAGE_LABEL = re.compile(r'^\s*(?:\d+|[ivxlcdm]+)\s*\n', re.IGNORECASE)
_CASE_WORD = r"(?:[A-Z][A-Za-z0-9'’&.\-]*|of|the|for|and|on|behalf)"
NEARBY_CAPTION = re.compile(
    rf"(?P<name>{_CASE_WORD}(?:\s+{_CASE_WORD}){{0,8}}\s+v\.\s+"
    rf"{_CASE_WORD}(?:\s+{_CASE_WORD}){{0,8}})"
)
QUOTE = re.compile(r'["“]([^"“”]{%d,})["”]' % MIN_QUOTE)


@dataclass(frozen=True)
class Authority:
    """One cited authority as it appears in the brief."""
    cites: tuple[str, ...]          # primary + parallel citations, as corrected
    case_name: str | None           # the brief's own rendering (may be OCR-noisy)
    context: str                    # text around the first cite
    quotes: tuple[str, ...]         # quoted passages attributed to this authority
    span: tuple[int, int]


def join_pdf_pages(pages) -> str:
    '''Join extracted PDF pages without laundering printed page labels into prose.'''
    return '\n'.join(LEADING_PAGE_LABEL.sub('', page or '', count=1)
                     for page in pages)


def _name(c: FullCaseCitation) -> str | None:
    p, d = c.metadata.plaintiff, c.metadata.defendant
    if p and d:
        return f"{p} v. {d}"
    return None


def _repair_split_name(name: str | None, cleaned: str, cite_start: int) -> str | None:
    """Rejoin a party name hyphenated by PDF line wrapping before its cite."""
    if not name or not name.rstrip().endswith("-"):
        return name
    tail = cleaned[max(0, cite_start - 80):cite_start]
    continuation = re.search(r"-\s+([a-z][a-z'-]*)\s*,?\s*$", tail)
    if continuation is None:
        return name
    return name.rstrip()[:-1] + continuation.group(1)


def _nearby_caption(cleaned: str, cite_start: int) -> str | None:
    """Recover the last explicit caption near an otherwise unnamed reporter cite.

    This is deliberately a narrow fallback: it never replaces eyecite metadata and
    never looks farther than MAX_CAPTION_DISTANCE. A recovered wrong caption will
    fail party-name agreement rather than verifying the citation.
    """
    start = max(0, cite_start - MAX_CAPTION_DISTANCE)
    matches = list(NEARBY_CAPTION.finditer(cleaned[start:cite_start]))
    return matches[-1].group("name") if matches else None


def extract_authorities(text: str) -> tuple[str, list[Authority]]:
    """Return (cleaned_text, authorities). Cleaned text is what spans refer to."""
    cleaned = clean_text(text, ["all_whitespace"])
    cites = [c for c in get_citations(cleaned) if isinstance(c, FullCaseCitation)]
    cites.sort(key=lambda c: c.span())

    # Merge adjacent citations (parallel-cite chains) into one authority.
    groups: list[list[FullCaseCitation]] = []
    for c in cites:
        separator = cleaned[groups[-1][-1].span()[1]:c.span()[0]] if groups else ''
        if (groups
                and c.span()[0] - groups[-1][-1].span()[1] < ADJACENT
                and not re.search(r'[a-z]', separator, re.IGNORECASE)):
            groups[-1].append(c)
        else:
            groups.append([c])

    # Attribute quotes: everything between an authority's last cite and the next
    # authority's first cite belongs to this authority.
    authorities: list[Authority] = []
    seen: set[str] = set()
    for i, group in enumerate(groups):
        lo = group[0].span()[0]
        hi = group[-1].span()[1]
        next_cite = groups[i + 1][0].span()[0] if i + 1 < len(groups) else len(cleaned)
        window_end = min(next_cite, hi + MAX_QUOTE_DISTANCE)
        primary = group[0].corrected_citation()
        if primary in seen:
            continue
        seen.add(primary)
        parsed_name = next((_name(c) for c in group if _name(c)), None)
        case_name = _repair_split_name(
            parsed_name or _nearby_caption(cleaned, lo), cleaned, lo)
        authorities.append(Authority(
            cites=tuple(c.corrected_citation() for c in group),
            case_name=case_name,
            context=" ".join(cleaned[max(0, lo - 150):hi + 80].split()),
            quotes=tuple(m.group(1).strip() for m in QUOTE.finditer(cleaned[hi:window_end])),
            span=(lo, hi),
        ))
    return cleaned, authorities
