# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""synthetic — a generic seam: two independent sources that should agree.

Two producers observe the same set of things. Most of the time they corroborate
(same true value, independent noise). A hidden minority genuinely **clash**:
there the two sources straddle the truth symmetrically (A high, B low), so the
*mean still looks normal* — the disagreement is only visible if you keep both
sources and compare them at the seam. A few things are seen by only one source
(orphans). ``truth_clashes`` is the locked ground truth used only to grade.
"""

from __future__ import annotations

import numpy as np

from noesis.seam.model import Reading, SeamCase

_QUANTITY = "q"


def generic_seam(
    n_things: int = 400,
    clash_frac: float = 0.08,
    orphan_frac: float = 0.05,
    *,
    noise: float = 1.0,
    scale: float = 1.0,
    clash_offset: float = 6.0,
    seed: int = 11,
) -> SeamCase:
    rng = np.random.default_rng(seed)
    truth_vals = rng.normal(50.0, 10.0, size=n_things)
    is_clash = rng.random(n_things) < clash_frac
    is_orphan = (~is_clash) & (rng.random(n_things) < orphan_frac)

    readings: list[Reading] = []
    truth_clashes: set = set()
    for i in range(n_things):
        key = (i, _QUANTITY)
        t = truth_vals[i]
        a = t + rng.normal(0, noise)
        if is_clash[i]:
            delta = clash_offset * scale * (1.0 + rng.random())  # both sources wrong, opposite ways
            a, b = t + delta, t - delta
            truth_clashes.add(key)
        else:
            b = t + rng.normal(0, noise)
        readings.append(Reading("source_a", key, float(a), scale))
        if not is_orphan[i]:
            readings.append(Reading("source_b", key, float(b), scale))

    rng.shuffle(readings)  # sources arrive independently ordered — alignment must be by key
    return SeamCase(readings, truth_clashes, ("source_a", "source_b"), label="generic")
