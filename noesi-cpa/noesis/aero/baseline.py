# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""baseline — Thing B: what a *healthy* sensor should read right now.

This is the one hard organ the result rests on. It fits a small standardized
ridge curve from flight conditions to sensor values using only this engine's
early life, then compares later observations against that response.

  * No fleet training and no hidden physics model; the early reference cycles
    are the complete support for each prediction.
  * Per-engine, against its own start, so factory spread and unknown initial
    health cancel out.
  * **It refuses.** If the engine is flying a condition it never flew while
    healthy, ``predict`` returns ``None`` rather than fabricate an expectation.
    That refusal is COG's ORPHAN honesty, in sensor space.

``NaiveBaseline`` is the deliberately-dishonest control: same interface, but it
ignores flight conditions entirely. The gap between the two, measured in
``first_result``, is the proof the monitor detects wear and not weather.
"""

from __future__ import annotations

import numpy as np


class HealthyBaseline:
    """Per-engine, flight-condition-matched expectation with a refuse option.

    Models "what each sensor reads as a smooth function of the flight numbers",
    fit only on this engine's early life (ridge regression on standardized flight
    conditions plus their squares). ``predict`` returns that expected value and
    the healthy residual scatter — and **refuses** (returns ``None``) when the
    current flight sits too far outside the reference envelope to trust, measured
    by Mahalanobis distance. That refusal is the honesty gate in sensor space.
    """

    def __init__(
        self,
        *,
        n_ref: int = 120,
        ridge: float = 1.0,
        refuse_mahalanobis: float = 3.5,
        wobble_floor: float = 1.0,
    ) -> None:
        if n_ref < 2:
            raise ValueError("n_ref must be at least 2")
        if ridge < 0 or refuse_mahalanobis <= 0 or wobble_floor <= 0:
            raise ValueError("baseline scales and thresholds must be positive")
        self.n_ref = n_ref
        self.ridge = ridge
        self.refuse_mahalanobis = refuse_mahalanobis
        self.wobble_floor = wobble_floor
        self._coef: np.ndarray | None = None      # (n_features, n_sensor)
        self._wobble: np.ndarray | None = None     # residual std per sensor
        self._mu: np.ndarray | None = None         # healthy condition mean
        self._inv_cov: np.ndarray | None = None    # inverse cond covariance (extrapolation guard)
        self._w_mean: np.ndarray | None = None
        self._w_scale: np.ndarray | None = None

    @staticmethod
    def _design(w: np.ndarray) -> np.ndarray:
        """[1, conditions, conditions^2] — smooth response, no cross terms."""
        w = np.atleast_2d(np.asarray(w, dtype=float))
        return np.concatenate([np.ones((len(w), 1)), w, w * w], axis=1)

    def fit(self, healthy_w: np.ndarray, healthy_x: np.ndarray) -> None:
        """Learn the healthy response from this engine's early, healthy cycles."""
        w = np.asarray(healthy_w, dtype=float)[: self.n_ref]
        x = np.asarray(healthy_x, dtype=float)[: self.n_ref]
        if w.ndim != 2 or x.ndim != 2 or len(w) != len(x) or len(w) < 2:
            raise ValueError("healthy W/X must be matching 2-D arrays with >=2 rows")
        if not np.isfinite(w).all() or not np.isfinite(x).all():
            raise ValueError("healthy W/X must be finite")
        # N-CMAPSS mixes altitude in feet with Mach near one. Standardization is
        # part of the model, not optional preprocessing by a caller.
        self._w_mean = w.mean(axis=0)
        self._w_scale = np.clip(w.std(axis=0), 1e-9, None)
        wz = (w - self._w_mean) / self._w_scale
        phi = self._design(wz)
        gram = phi.T @ phi + self.ridge * np.eye(phi.shape[1])
        self._coef = np.linalg.solve(gram, phi.T @ x)
        self._wobble = np.clip((x - phi @ self._coef).std(axis=0), self.wobble_floor, None)
        self._mu = wz.mean(axis=0)
        covariance = np.atleast_2d(np.cov(wz, rowvar=False))
        self._inv_cov = np.linalg.pinv(
            covariance + 1e-6 * np.eye(wz.shape[1])
        )

    @property
    def ready(self) -> bool:
        return self._coef is not None

    def predict(self, w: np.ndarray) -> tuple[np.ndarray, np.ndarray] | None:
        """Return (expected sensors, healthy wobble) or None if it can't compare."""
        if not self.ready:
            return None
        wv = np.asarray(w, dtype=float)
        if wv.shape != self._w_mean.shape or not np.isfinite(wv).all():
            return None
        wz = (wv - self._w_mean) / self._w_scale
        delta = wz - self._mu
        distance_sq = float(delta @ self._inv_cov @ delta)
        if np.sqrt(max(distance_sq, 0.0)) > self.refuse_mahalanobis:
            return None  # flying something it never flew while healthy -> refuse
        expected = (self._design(wz) @ self._coef)[0]
        return expected, self._wobble


class NaiveBaseline:
    """The control: 'higher than before?', blind to flight conditions.

    It differs from the honest baseline in exactly one thing — its expected value
    is a fixed constant instead of tracking the flight. It uses the *same*
    tolerance band (sensor-noise scale, ``wobble_floor``) and the same drift rule,
    so the comparison isolates flight-condition matching and nothing else. Because
    its expectation never moves, a hot high-load mission block reads as sustained
    drift: it screams on takeoff.
    """

    def __init__(self, *, n_ref: int = 60, wobble_floor: float = 1.0) -> None:
        if n_ref < 2 or wobble_floor <= 0:
            raise ValueError("n_ref must be >=2 and wobble_floor positive")
        self.n_ref = n_ref
        self.wobble_floor = wobble_floor
        self._mean: np.ndarray | None = None
        self._wobble: np.ndarray | None = None

    def fit(self, healthy_w: np.ndarray, healthy_x: np.ndarray) -> None:  # noqa: ARG002 — w ignored on purpose
        x = np.asarray(healthy_x, dtype=float)[: self.n_ref]
        if x.ndim != 2 or len(x) < 2 or not np.isfinite(x).all():
            raise ValueError("healthy X must be a finite 2-D array with >=2 rows")
        self._mean = x.mean(axis=0)
        # Same sensor-noise-scale band the matched baseline earns at fixed conditions,
        # set from cycle-to-cycle jitter (median absolute step), not the flight spread.
        step = np.abs(np.diff(x, axis=0))
        self._wobble = np.clip(np.median(step, axis=0), self.wobble_floor, None)

    @property
    def ready(self) -> bool:
        return self._mean is not None

    def predict(self, w: np.ndarray) -> tuple[np.ndarray, np.ndarray] | None:  # noqa: ARG002
        if not self.ready:
            return None
        return self._mean, self._wobble
