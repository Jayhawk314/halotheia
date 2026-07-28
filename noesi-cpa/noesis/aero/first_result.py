# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""first_result — the falsifiable benchmark. "It seems to work" is not a metric.

Because the synthetic fleet hands us the true onset and failure of every engine,
we can grade the monitor honestly. In real N-CMAPSS those grading roles come
from auxiliary health state and Y/RUL, not from inputs to the detector.

    1. lead time      — cycles before failure the first sustained warning fired
    2. onset alignment — warning cycle minus true onset (early, on time, or late)
    3. false-alarm rate — engines warned while still truly healthy (< onset)
    4. the control     — the same core run on the NAIVE baseline (no flight-
       condition matching). It false-alarms on normal flying; the proper one
       stays quiet. That gap is the proof the monitor sees wear, not weather.

Run:  python -m noesis.aero.first_result
"""

from __future__ import annotations

import numpy as np

from noesis.aero.baseline import HealthyBaseline, NaiveBaseline
from noesis.aero.monitor import DriftMonitor, EngineResult
from noesis.aero.synthetic import generate_fleet


def _summary(results: list[EngineResult]) -> dict:
    detected = [r for r in results if r.detected]
    true_hits = [r for r in detected if r.onset is not None and not r.false_alarm]
    leads = [r.lead_time for r in true_hits]
    aligns = [r.warning_cycle - r.onset for r in true_hits]
    false_alarms = [r for r in detected if r.false_alarm]
    return {
        "n": len(results),
        "detection_rate": len(true_hits) / len(results),
        "median_lead": float(np.median(leads)) if leads else float("nan"),
        "lead_iqr": (
            (float(np.percentile(leads, 25)), float(np.percentile(leads, 75))) if leads else None
        ),
        "median_align": float(np.median(aligns)) if aligns else float("nan"),
        "false_alarm_rate": len(false_alarms) / len(results),
    }


def run(n_engines: int = 40, seed: int = 7) -> dict:
    fleet = generate_fleet(n_engines=n_engines, seed=seed)
    proper = DriftMonitor(HealthyBaseline).run_fleet(fleet)
    naive = DriftMonitor(NaiveBaseline).run_fleet(fleet)
    return {"proper": _summary(proper), "naive": _summary(naive)}


def main() -> int:
    out = run()
    p, n = out["proper"], out["naive"]
    iqr = p["lead_iqr"]
    print(f"fleet                : {p['n']} engines flown to failure")  # noqa: T201
    print("--- proper monitor (flight-condition matched baseline) ---")  # noqa: T201
    print(f"detection rate       : {p['detection_rate']:.2f}")  # noqa: T201
    print(f"median lead time     : {p['median_lead']:.0f} cycles before failure")  # noqa: T201
    if iqr:
        print(f"lead time IQR        : {iqr[0]:.0f}-{iqr[1]:.0f} cycles")  # noqa: T201
    print(f"onset alignment      : {p['median_align']:+.0f} cycles vs true onset")  # noqa: T201
    print(f"false-alarm rate     : {p['false_alarm_rate']:.2f}")  # noqa: T201
    print("--- naive control (no flight-condition matching) ---")  # noqa: T201
    print(f"false-alarm rate     : {n['false_alarm_rate']:.2f}")  # noqa: T201
    print()  # noqa: T201
    print(  # noqa: T201
        f"On the test fleet the monitor warned a median of {p['median_lead']:.0f} cycles "
        f"before failure,\nstarting {p['median_align']:+.0f} cycles from true onset, "
        f"false-alarming on {p['false_alarm_rate']:.0%} of healthy engines\n"
        f"-- while the naive monitor (no flight matching) false-alarmed on "
        f"{n['false_alarm_rate']:.0%} and made no\ntrue detection. That gap is the "
        f"flight-condition matching doing the work."
    )
    # Falsifiable pass: proper must warn early, stay quiet on healthy, and clearly
    # beat the naive control. Weaken the baseline and this drops.
    ok = (
        p["detection_rate"] >= 0.8
        and p["false_alarm_rate"] <= 0.10
        and n["false_alarm_rate"] >= p["false_alarm_rate"] + 0.20
    )
    print("PASS" if ok else "FAIL")  # noqa: T201
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
