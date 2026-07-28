# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""synthetic — an N-CMAPSS-shaped fleet with known ground truth.

Real N-CMAPSS is high-fidelity simulation whose ``.h5`` files you download from
NASA PCoE. The real files contain many 1 Hz samples per flight; this fixture has
the same 4-condition/14-sensor dimensionality and flight-condition trap, but
only one synthetic observation per cycle.

  * ``w``  — flight conditions (altitude, mach, throttle, inlet temp). These
    walk slowly cycle-to-cycle (missions come in blocks), so a monitor that
    ignores them mistakes a run of hot high-load flights for wear. That
    auto-correlation is the flight-condition trap, reproduced honestly.
  * ``x``  — sensors. Each healthy sensor is a smooth function of ``w`` plus
    noise: they swing with the flight, not with wear.
  * wear   — after a hidden ``onset`` cycle, a degradation term grows and pushes
    a subset of sensors away from healthy, reaching failure at ``failure``.

``onset`` and ``failure`` are locked ground truth (analogous to N-CMAPSS
auxiliary health state and Y/RUL). The
monitor is only ever handed ``w`` and ``x``; the truth is used *only* to grade.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

COND_NAMES = ("alt", "Mach", "TRA", "T2")
SENSOR_NAMES = (
    "Wf", "Nf", "Nc", "T24", "T30", "T48", "T50",
    "P15", "P2", "P21", "P24", "Ps30", "P40", "P50",
)
_N_COND = len(COND_NAMES)
_N_SENSOR = len(SENSOR_NAMES)


@dataclass
class EngineRun:
    """One engine flown to failure. Cycles are time-ordered."""

    engine_id: int
    cycles: list[dict] = field(default_factory=list)  # each: {engine, cycle, w, x}
    onset: int | None = 0  # ground truth: first unhealthy cycle, if observed
    failure: int = 0   # ground truth: run-to-failure length (locked)


def _sensor_map(rng: np.random.Generator) -> np.ndarray:
    """A fixed smooth linear response of every sensor to flight conditions."""
    return rng.normal(0.0, 1.0, size=(_N_SENSOR, _N_COND))


def _wear_mask(rng: np.random.Generator) -> np.ndarray:
    """Which sensors a fault actually moves (some carry no fault signal)."""
    mask = rng.random(_N_SENSOR) < 0.5
    if not mask.any():
        mask[rng.integers(_N_SENSOR)] = True
    return mask.astype(float)


def generate_engine(engine_id: int, rng: np.random.Generator, *, sensor_map: np.ndarray) -> EngineRun:
    life = int(rng.integers(260, 420))          # cycles to failure, varies per engine
    onset = int(life * rng.uniform(0.55, 0.72))  # degradation begins here (>= 143 cycles)
    wear_mask = _wear_mask(rng)
    noise = 1.0

    # Flight conditions as a mean-reverting (Ornstein-Uhlenbeck) walk: bounded to
    # the flight envelope like a real engine, but auto-correlated so missions come
    # in blocks. Bounded means the early healthy library covers what it later sees;
    # auto-correlated is the trap the naive control falls into.
    mu, theta, sigma = 0.5, 0.08, 0.11
    w = rng.uniform(0.35, 0.65, size=_N_COND)
    run = EngineRun(engine_id=engine_id, onset=onset, failure=life)
    for c in range(life):
        w = np.clip(w + theta * (mu - w) + rng.normal(0.0, sigma, size=_N_COND), 0.05, 0.95)
        # Sensors swing hard with the flight — a strong smooth (linear + mild
        # quadratic) response, so no baseline is a perfect oracle.
        d = w - 0.5
        healthy = sensor_map @ d * 10.0 + sensor_map @ (d * d) * 4.0
        if c >= onset:
            frac = (c - onset) / max(1, life - onset)      # 0 at onset -> 1 at failure
            wear = wear_mask * (12.0 * frac**1.3)          # monotone degradation
        else:
            wear = np.zeros(_N_SENSOR)
        x = healthy + wear + rng.normal(0.0, noise, size=_N_SENSOR)
        run.cycles.append(
            {"engine": engine_id, "cycle": c, "w": w.copy(), "x": x}
        )
    return run


def generate_fleet(n_engines: int = 40, seed: int = 7) -> list[EngineRun]:
    """A reproducible fleet flown to failure. Same shape as N-CMAPSS DS02."""
    rng = np.random.default_rng(seed)
    sensor_map = _sensor_map(rng)
    return [generate_engine(i, rng, sensor_map=sensor_map) for i in range(n_engines)]
