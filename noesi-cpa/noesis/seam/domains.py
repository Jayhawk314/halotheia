# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""Synthetic GRID- and SEC-shaped fixtures for the scalar CLASH demo.

These are not integrations with the sibling repositories. Use
``noesis.seam.repository_result`` for that compatibility check. GRID owns a
relative-discrepancy policy while SEC owns a structured Gray-modification
policy; neither is faithfully reduced to this scalar z-gap.

  * **GRID** — two balancing authorities independently meter the power on the
    same tie-lines. They should agree; where their metering disagrees is an
    inadvertent-interchange / settlement dispute. Symmetric disputes (one reads
    high, the neighbor low) net to ~zero on the merged interchange total, so a
    single-feed pipeline misses them — exactly the seam a two-source check owns.

  * **SEC** — Gray coherence: two independently-derived execution paths that are
    supposed to commute to the same end state (lock-then-read vs read-then-lock,
    two orderings of the same operations). A scenario where the two paths' state
    fingerprints diverge is a coherence violation — a race / use-after-free class
    bug. Each path alone looks fine; only comparing the paths reveals it.
"""

from __future__ import annotations

import numpy as np

from noesis.seam.model import Reading, SeamCase


def grid_seam(n_ties: int = 300, clash_frac: float = 0.07, *, seed: int = 21) -> SeamCase:
    rng = np.random.default_rng(seed)
    hours = 4
    meter_noise, meter_tol, dispute = 2.0, 3.0, 40.0
    readings: list[Reading] = []
    truth: set = set()
    for tie in range(n_ties):
        base = rng.uniform(-800, 800)  # scheduled MW on the tie-line
        for h in range(hours):
            key = (tie, h, "interchange_mw")
            flow = base + rng.normal(0, 15)
            a = flow + rng.normal(0, meter_noise)
            if rng.random() < clash_frac:
                d = dispute * (0.6 + rng.random())     # metering dispute, opposite signs
                a, b = flow + d, flow - d
                truth.add(key)
            else:
                b = flow + rng.normal(0, meter_noise)
            readings.append(Reading("iso_east", key, float(a), meter_tol))
            readings.append(Reading("iso_west", key, float(b), meter_tol))
    rng.shuffle(readings)
    return SeamCase(readings, truth, ("iso_east", "iso_west"), label="grid")


def sec_seam(n_scenarios: int = 300, clash_frac: float = 0.06, *, seed: int = 31) -> SeamCase:
    rng = np.random.default_rng(seed)
    invariants = ("final_state", "refcount")
    jitter, tol, divergence = 0.05, 1.0, 9.0
    readings: list[Reading] = []
    truth: set = set()
    for s in range(n_scenarios):
        for inv in invariants:
            key = (s, inv)
            fingerprint = rng.normal(0, 5)          # the state both paths should reach
            p1 = fingerprint + rng.normal(0, jitter)
            if rng.random() < clash_frac:
                d = divergence * (0.7 + rng.random())  # the two paths diverge -> a bug
                p1, p2 = fingerprint + d, fingerprint - d
                truth.add(key)
            else:
                p2 = fingerprint + rng.normal(0, jitter)
            readings.append(Reading("path_lock_read", key, float(p1), tol))
            readings.append(Reading("path_read_lock", key, float(p2), tol))
    rng.shuffle(readings)
    return SeamCase(readings, truth, ("path_lock_read", "path_read_lock"), label="sec")
