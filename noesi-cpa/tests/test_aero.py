# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""Tests for the AERO drift monitor: the falsifiable result and the honest core."""

from __future__ import annotations

import numpy as np
import pytest

from noesis.aero import DriftMonitor, HealthyBaseline, NaiveBaseline, generate_fleet
from noesis.aero.first_result import run as first_result
from noesis.aero.ncmapss import NCMAPSSSchemaError, _h5_ranges, runs_from_arrays


def test_first_result_passes_and_beats_naive() -> None:
    out = first_result()
    proper, naive = out["proper"], out["naive"]
    # Matched baseline: catches essentially every engine, well before failure, quietly.
    assert proper["detection_rate"] >= 0.9
    assert proper["false_alarm_rate"] <= 0.05
    assert proper["median_lead"] > 20
    # The control proves the flight-condition matching is doing the work.
    assert naive["false_alarm_rate"] >= proper["false_alarm_rate"] + 0.5


def test_baseline_refuses_off_envelope() -> None:
    fleet = generate_fleet(n_engines=1, seed=1)
    cycles = fleet[0].cycles
    model = HealthyBaseline(n_ref=120)
    model.fit(
        np.array([c["w"] for c in cycles[:120]]),
        np.array([c["x"] for c in cycles[:120]]),
    )
    # A flight condition far outside anything seen while healthy -> honest refusal.
    assert model.predict(np.full(4, 5.0)) is None
    # A condition it did fly while healthy -> a real prediction.
    assert model.predict(cycles[10]["w"]) is not None


def test_naive_screams_on_healthy_flying() -> None:
    fleet = generate_fleet(n_engines=8, seed=3)
    naive = DriftMonitor(NaiveBaseline).run_fleet(fleet)
    # Blind to flight conditions, the naive monitor false-alarms on healthy engines.
    assert sum(r.false_alarm for r in naive) >= len(naive) // 2


def test_wobble_bounds_confidence() -> None:
    # You cannot be more certain than your reasons: wobble never dips below the floor.
    fleet = generate_fleet(n_engines=1, seed=2)
    cycles = fleet[0].cycles
    model = HealthyBaseline(n_ref=120, wobble_floor=1.0)
    model.fit(
        np.array([c["w"] for c in cycles[:120]]),
        np.array([c["x"] for c in cycles[:120]]),
    )
    _, wobble = model.predict(cycles[5]["w"])
    assert np.all(wobble >= 1.0)


def _ncmapss_array_fixture():
    # Deliberately shuffled A columns prove ingestion follows A_var names rather
    # than assuming unit/cycle live at hard-coded positions.
    aux_names = ("hs", "Fc", "unit", "cycle")
    aux = np.array(
        [
            [1, 1, 1, 1],
            [1, 1, 1, 1],
            [0, 1, 1, 2],
            [0, 1, 1, 2],
            [1, 2, 2, 4],
            [1, 2, 2, 4],
            [1, 2, 2, 5],
            [1, 2, 2, 5],
        ],
        dtype=float,
    )
    w = np.arange(8 * 4, dtype=float).reshape(8, 4)
    x = np.arange(8 * 3, dtype=float).reshape(8, 3)
    rul = np.array([2, 2, 1, 1, 2, 2, 1, 1], dtype=float)
    return w, x, aux, rul, aux_names


def test_ncmapss_rows_become_real_flight_cycles() -> None:
    w, x, aux, rul, names = _ncmapss_array_fixture()
    runs = runs_from_arrays(
        w,
        x,
        aux,
        rul,
        aux_names=names,
        aggregation="mean",
    )
    assert [run.engine_id for run in runs] == [1, 2]
    first, second = runs
    assert [cycle["cycle"] for cycle in first.cycles] == [1, 2]
    assert first.cycles[0]["samples"] == 2
    assert np.allclose(first.cycles[0]["w"], w[:2].mean(axis=0))
    assert first.failure == 3
    assert first.onset == 2
    assert second.failure == 6
    assert second.onset is None  # truncated/all-healthy observation is unknown onset


def test_ncmapss_rejects_inconsistent_rul_or_noncontiguous_flights() -> None:
    w, x, aux, rul, names = _ncmapss_array_fixture()
    bad_rul = rul.copy()
    bad_rul[2:4] = 4  # cycle + RUL no longer names one end-of-life cycle
    with pytest.raises(NCMAPSSSchemaError, match="inconsistent"):
        runs_from_arrays(w, x, aux, bad_rul, aux_names=names)

    order = np.array([0, 1, 2, 3, 0])
    with pytest.raises(NCMAPSSSchemaError, match="not contiguous"):
        runs_from_arrays(
            w[order],
            x[order],
            aux[order],
            rul[order],
            aux_names=names,
        )


def test_ncmapss_chunk_scan_keeps_flights_crossing_chunk_boundaries() -> None:
    _, _, aux, _, _ = _ncmapss_array_fixture()

    class ArrayDataset:
        def __init__(self, values):
            self.values = values
            self.shape = values.shape

        def __getitem__(self, item):
            return self.values[item]

    ranges = _h5_ranges(
        ArrayDataset(aux),
        unit_col=2,
        cycle_col=3,
        chunk_rows=3,
    )
    assert ranges == [
        (0, 2, 1, 1),
        (2, 4, 1, 2),
        (4, 6, 2, 4),
        (6, 8, 2, 5),
    ]


def test_baseline_scales_real_world_condition_units_internally() -> None:
    rng = np.random.default_rng(42)
    center = np.array([30_000.0, 0.72, 78.0, 520.0])
    spread = np.array([4_000.0, 0.08, 9.0, 12.0])
    w = center + rng.normal(size=(30, 4)) * spread
    x = np.column_stack(
        (
            0.01 * w[:, 0] + 2.0 * w[:, 1],
            0.5 * w[:, 2] - 0.1 * w[:, 3],
        )
    )
    model = HealthyBaseline(n_ref=30, wobble_floor=0.1)
    model.fit(w, x)
    prediction = model.predict(w[5])
    assert prediction is not None
    expected, wobble = prediction
    assert np.isfinite(expected).all()
    assert np.all(wobble >= 0.1)
    assert model.predict(np.array([100_000.0, 2.0, 300.0, 900.0])) is None


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-q"]))
