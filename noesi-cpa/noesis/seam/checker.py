# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""Scalar comparison policy used by the synthetic CLASH benchmark.

For each matched numeric pair it computes disagreement in tolerance units,
``z = |a - b| / scale``. This is one swappable agreement policy, not the
shared GRID/SEC core: those repositories retain their native relative and Gray
coherence policies.

  * **AGREE**  — within tolerance; the two sources corroborate.
  * **CLASH**  — disagree beyond ``z_threshold``; a synthetic seam defect.
  * **ORPHAN** — only one source saw it; can't compare, won't pretend to.
  * **AMBIGUOUS** — duplicate or unexpected sources make comparison unsafe.

``MergedChecker`` is an information-destroying control: it consumes only
the *merged* feed (the mean of the two sources per key) and does single-source
outlier detection. A symmetric clash leaves the mean looking normal.
"""

from __future__ import annotations

from collections import defaultdict

import numpy as np

from noesis.seam.aligner import align_detailed
from noesis.seam.model import Reading, Verdict


class ClashChecker:
    """Keeps both sources; flags where they disagree at the seam."""

    def __init__(
        self,
        *,
        z_threshold: float = 4.0,
        sources: tuple[str, str] | None = None,
    ) -> None:
        if z_threshold <= 0:
            raise ValueError("z_threshold must be positive")
        self.z_threshold = z_threshold
        self.sources = sources

    def judge_pair(self, a: Reading, b: Reading) -> Verdict:
        scale = max((a.scale + b.scale) / 2.0, 1e-9)
        z = abs(a.value - b.value) / scale
        verdict = "CLASH" if z > self.z_threshold else "AGREE"
        return Verdict(a.key, verdict, z, {a.source: a.value, b.source: b.value})

    def check(self, readings: list[Reading]) -> list[Verdict]:
        alignment = align_detailed(readings, self.sources)
        verdicts = [self.judge_pair(a, b) for a, b in alignment.pairs]
        verdicts += [
            Verdict(
                o.key,
                "ORPHAN",
                None,
                {o.source: o.value},
                "counterpart from the other source was not observed",
            )
            for o in alignment.orphans
        ]
        verdicts += [
            Verdict(
                issue.key,
                "AMBIGUOUS",
                None,
                {
                    f"{reading.source}[{index}]": reading.value
                    for index, reading in enumerate(issue.readings)
                },
                issue.reason,
            )
            for issue in alignment.ambiguous
        ]
        return verdicts

    def flagged(self, readings: list[Reading]) -> set:
        return {v.key for v in self.check(readings) if v.verdict == "CLASH"}


class MergedChecker:
    """The control: only the merged feed, so seam disagreements are invisible."""

    def __init__(self, *, z_threshold: float = 4.0) -> None:
        self.z_threshold = z_threshold

    def flagged(self, readings: list[Reading]) -> set:
        # Merge each key to a single value (what a pre-merged pipeline stores),
        # then flag population outliers per quantity — the best a single feed can do.
        merged: dict[tuple, float] = {}
        for key, group in _by_key(readings).items():
            merged[key] = float(np.mean([r.value for r in group]))
        by_quantity: dict = defaultdict(list)
        for key, val in merged.items():
            by_quantity[key[-1]].append((key, val))  # last key field = quantity name
        out: set = set()
        for items in by_quantity.values():
            vals = np.array([val for _, val in items])
            mu, sd = vals.mean(), (vals.std() or 1e-9)
            for key, val in items:
                if abs(val - mu) / sd > self.z_threshold:
                    out.add(key)
        return out


def _by_key(readings: list[Reading]) -> dict[tuple, list[Reading]]:
    d: dict[tuple, list[Reading]] = defaultdict(list)
    for r in readings:
        d[r.key].append(r)
    return d


def score(flagged: set, truth: set) -> dict:
    """Precision/recall of flagged clashes against ground truth."""
    tp = len(flagged & truth)
    precision = tp / len(flagged) if flagged else 1.0
    recall = tp / len(truth) if truth else 1.0
    f1 = 2 * precision * recall / (precision + recall) if (precision + recall) else 0.0
    return {"precision": precision, "recall": recall, "f1": f1, "flagged": len(flagged)}
