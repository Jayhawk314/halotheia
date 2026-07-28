# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""Numeric-demo alignment with explicit orphan and ambiguity handling.

Readings are grouped by ``key``. A key seen by only one expected source is an
orphan. Duplicate or unexpected sources are ambiguous and are never silently
truncated to the first two observations.
"""

from __future__ import annotations

from collections import defaultdict

from collections.abc import Iterable

from noesis.seam.model import Alignment, AlignmentIssue, Reading


def align_detailed(
    readings: Iterable[Reading],
    sources: tuple[str, str] | None = None,
) -> Alignment:
    """Align readings without silently discarding malformed source groups."""
    if sources is not None and (len(sources) != 2 or sources[0] == sources[1]):
        raise ValueError("sources must name exactly two distinct producers")
    by_key: dict[tuple, list[Reading]] = defaultdict(list)
    for r in readings:
        by_key[r.key].append(r)

    out = Alignment()
    expected = set(sources) if sources is not None else None
    for key in sorted(by_key, key=repr):
        group = by_key[key]
        grouped: dict[str, list[Reading]] = defaultdict(list)
        for reading in group:
            grouped[reading.source].append(reading)
        duplicates = sorted(source for source, rows in grouped.items() if len(rows) > 1)
        unknown = sorted(set(grouped) - expected) if expected is not None else []
        too_many = expected is None and len(grouped) > 2
        if duplicates or unknown or too_many:
            reasons = []
            if duplicates:
                reasons.append(f"duplicate source(s): {', '.join(duplicates)}")
            if unknown:
                reasons.append(f"unexpected source(s): {', '.join(unknown)}")
            if too_many:
                reasons.append("more than two sources without an expected pair")
            out.ambiguous.append(AlignmentIssue(key, tuple(group), "; ".join(reasons)))
            continue
        if sources is not None and all(source in grouped for source in sources):
            out.pairs.append((grouped[sources[0]][0], grouped[sources[1]][0]))
        elif sources is not None:
            observed = [grouped[source][0] for source in sources if source in grouped]
            out.orphans.extend(observed)
        elif len(grouped) == 2:
            first, second = sorted(grouped)
            out.pairs.append((grouped[first][0], grouped[second][0]))
        else:
            out.orphans.extend(group)
    return out


def align(readings: list[Reading]) -> tuple[list[tuple[Reading, Reading]], list[Reading]]:
    """Compatibility API; reject ambiguous groups instead of truncating them."""
    result = align_detailed(readings)
    if result.ambiguous:
        raise ValueError(result.ambiguous[0].reason)
    return result.pairs, result.orphans
