# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""monitor — the FIXED core: consistency -> drift -> judge, per engine.

This is the part that never learns what a jet engine is. It consumes ``(w, x)``
cycles and a baseline (Thing B) and applies three shared, checkable steps:

  * **consistency_check** — gap per sensor = (actual - expected) / wobble, i.e.
    how many healthy-wobbles off the sensor sits, at matched flight conditions.
  * **drift_tracker** — a per-sensor persistence counter: a gap only counts once
    it has stayed past the band for several cycles running. A one-cycle blip is
    noise; sustained climb is signal.
  * **judge** — the engine is warned at the first cycle where any sensor's drift
    persists. Cycles the baseline refused carry no verdict (honest silence).

Swap the reader and expectation policy and this core can watch another DRIFT
domain. Pairwise GRID/SEC CLASH policies are hosted separately under
``noesis.seam``; they are not secretly this scalar drift rule.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from noesis.aero.synthetic import EngineRun


@dataclass
class EngineResult:
    engine_id: int
    warning_cycle: int | None      # first sustained drift warning, or None
    onset: int | None              # first unhealthy cycle, if ground truth is observed
    failure: int                   # ground truth (grading only)
    refused: int = 0               # cycles the baseline honestly declined to judge
    trace: list[dict] = field(default_factory=list)  # per-cycle {cycle, score, warned}

    @property
    def detected(self) -> bool:
        return self.warning_cycle is not None

    @property
    def lead_time(self) -> int | None:
        return None if self.warning_cycle is None else self.failure - self.warning_cycle

    @property
    def false_alarm(self) -> bool:
        """First warning fired while the engine was truly healthy (before onset)."""
        return (
            self.warning_cycle is not None
            and self.onset is not None
            and self.warning_cycle < self.onset
        )


class DriftMonitor:
    """Runs the fixed consistency/drift/judge core over one engine's stream."""

    def __init__(self, baseline_factory, *, z_threshold: float = 4.0, persistence: int = 5) -> None:
        self._make_baseline = baseline_factory
        self.z_threshold = z_threshold
        self.persistence = persistence

    def run_engine(self, run: EngineRun) -> EngineResult:
        baseline = self._make_baseline()
        n_ref = getattr(baseline, "n_ref", 25)
        if len(run.cycles) < 2:
            raise ValueError(f"engine {run.engine_id} has fewer than two cycles")

        # Fit Thing B on this engine's own early, healthy life.
        ref_w = np.array([c["w"] for c in run.cycles[:n_ref]])
        ref_x = np.array([c["x"] for c in run.cycles[:n_ref]])
        baseline.fit(ref_w, ref_x)

        result = EngineResult(run.engine_id, None, run.onset, run.failure)
        streak: np.ndarray | None = None  # per-sensor consecutive-exceedance counter
        for cyc in run.cycles:
            prediction = baseline.predict(cyc["w"])
            if prediction is None:
                result.refused += 1
                result.trace.append({"cycle": cyc["cycle"], "score": None, "warned": False})
                continue
            expected, wobble = prediction
            gap = (cyc["x"] - expected) / wobble          # consistency_check: z-gap per sensor
            if streak is None:
                streak = np.zeros_like(gap)
            over = np.abs(gap) > self.z_threshold          # drift_tracker: sustained exceedance
            streak = np.where(over, streak + 1, 0.0)
            score = float(np.abs(gap).max())
            warned = bool((streak >= self.persistence).any()) and result.warning_cycle is None
            if warned:
                result.warning_cycle = cyc["cycle"]        # judge: first sustained warning
            result.trace.append({"cycle": cyc["cycle"], "score": score, "warned": warned})
        return result

    def run_fleet(self, fleet: list[EngineRun]) -> list[EngineResult]:
        return [self.run_engine(run) for run in fleet]
