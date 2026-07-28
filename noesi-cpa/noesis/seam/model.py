# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""Numeric reading types used by the synthetic scalar CLASH policy.

A ``Reading`` is one source's numeric observation of one seam-thing. The policy never
knows whether ``key`` is (aircraft, timestamp), (grid-node, hour), or (scenario,
invariant) — only that two sources emitting the *same key* are observing the
*same thing*, and ought to agree to within ``scale`` (the natural tolerance for
that quantity, the CLASH analogue of DRIFT's healthy wobble).
"""

from __future__ import annotations

from dataclasses import dataclass, field
import math


@dataclass(frozen=True)
class Reading:
    source: str          # which independent producer this came from
    key: tuple           # the seam identity — same key => same thing observed
    value: float         # what this source says the value is
    scale: float = 1.0   # agreement tolerance for this quantity (disagreement unit)

    def __post_init__(self) -> None:
        if not self.source.strip():
            raise ValueError("source must be non-empty")
        if not isinstance(self.key, tuple) or not self.key:
            raise ValueError("key must be a non-empty tuple")
        if not math.isfinite(self.value):
            raise ValueError("value must be finite")
        if not math.isfinite(self.scale) or self.scale <= 0:
            raise ValueError("scale must be finite and positive")


@dataclass
class Verdict:
    key: tuple
    verdict: str         # AGREE | CLASH | ORPHAN | AMBIGUOUS
    z: float | None      # disagreement in tolerance units (None on refusal)
    values: dict = field(default_factory=dict)  # source -> value, for the receipt
    reason: str = ""


@dataclass(frozen=True)
class AlignmentIssue:
    key: tuple
    readings: tuple[Reading, ...]
    reason: str


@dataclass
class Alignment:
    pairs: list[tuple[Reading, Reading]] = field(default_factory=list)
    orphans: list[Reading] = field(default_factory=list)
    ambiguous: list[AlignmentIssue] = field(default_factory=list)


@dataclass
class SeamCase:
    """A pair of independently-made datasets plus the ground-truth clashes."""

    readings: list[Reading]
    truth_clashes: set             # keys that were genuinely made to disagree
    sources: tuple[str, str]
    label: str = "generic"
