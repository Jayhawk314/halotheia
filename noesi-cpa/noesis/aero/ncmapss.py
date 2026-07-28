# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""Schema-checked N-CMAPSS HDF5 ingestion at flight-cycle granularity.

N-CMAPSS records many 1 Hz samples inside each flight. The monitor's
persistence and lead-time units are flights, so this loader aggregates each
(unit, cycle) group to one robust summary instead of treating every HDF5 row as
a cycle. Ground-truth health state and RUL are retained only for grading.
"""

from __future__ import annotations

from collections.abc import Iterable
from pathlib import Path

import numpy as np

from noesis.aero.synthetic import EngineRun


class NCMAPSSSchemaError(ValueError):
    """The file cannot support an honest N-CMAPSS comparison."""


def _names(values: np.ndarray) -> list[str]:
    out = []
    for value in np.asarray(values).ravel():
        if isinstance(value, bytes):
            value = value.decode("utf-8")
        out.append(str(value).strip())
    return out


def _name_index(names: list[str], aliases: tuple[str, ...], label: str) -> int:
    normalized = {
        name.lower().replace("_", " ").strip(): index
        for index, name in enumerate(names)
    }
    for alias in aliases:
        if alias in normalized:
            return normalized[alias]
    raise NCMAPSSSchemaError(f"A_var has no {label} column; found {names}")


def _aux_columns(aux_names: list[str]) -> tuple[int, int, int]:
    unit = _name_index(aux_names, ("unit", "u"), "unit")
    cycle = _name_index(aux_names, ("cycle", "c"), "cycle")
    health = _name_index(
        aux_names,
        ("hs", "health state", "health"),
        "health state",
    )
    return unit, cycle, health


def _integer_column(values: np.ndarray, label: str) -> np.ndarray:
    values = np.asarray(values, dtype=float)
    if not np.isfinite(values).all() or not np.allclose(values, np.rint(values)):
        raise NCMAPSSSchemaError(f"{label} values must be finite integers")
    return np.rint(values).astype(int)


def _array_ranges(
    aux: np.ndarray,
    unit_col: int,
    cycle_col: int,
) -> list[tuple[int, int, int, int]]:
    units = _integer_column(aux[:, unit_col], "unit")
    cycles = _integer_column(aux[:, cycle_col], "cycle")
    keys = np.column_stack((units, cycles))
    if not len(keys):
        raise NCMAPSSSchemaError("N-CMAPSS split contains no rows")
    changes = np.flatnonzero(np.any(keys[1:] != keys[:-1], axis=1)) + 1
    starts = np.concatenate(([0], changes))
    stops = np.concatenate((changes, [len(keys)]))
    ranges = []
    closed: set[tuple[int, int]] = set()
    for start, stop in zip(starts, stops):
        key = (int(keys[start, 0]), int(keys[start, 1]))
        if key in closed:
            raise NCMAPSSSchemaError(
                f"rows for unit/cycle {key} are not contiguous"
            )
        closed.add(key)
        ranges.append((int(start), int(stop), key[0], key[1]))
    return ranges


def _h5_ranges(
    aux,
    unit_col: int,
    cycle_col: int,
    *,
    chunk_rows: int,
) -> list[tuple[int, int, int, int]]:
    """Scan only A in chunks; return small row ranges for each flight."""
    total = int(aux.shape[0])
    if total == 0:
        raise NCMAPSSSchemaError("N-CMAPSS split contains no rows")
    ranges: list[tuple[int, int, int, int]] = []
    closed: set[tuple[int, int]] = set()
    group_start = 0
    group_key: tuple[int, int] | None = None

    for offset in range(0, total, chunk_rows):
        stop = min(total, offset + chunk_rows)
        block = np.asarray(aux[offset:stop])
        units = _integer_column(block[:, unit_col], "unit")
        cycles = _integer_column(block[:, cycle_col], "cycle")
        keys = np.column_stack((units, cycles))
        changes = np.flatnonzero(np.any(keys[1:] != keys[:-1], axis=1)) + 1
        starts = np.concatenate(([0], changes))
        ends = np.concatenate((changes, [len(keys)]))
        for local_start, local_stop in zip(starts, ends):
            key = (
                int(keys[local_start, 0]),
                int(keys[local_start, 1]),
            )
            absolute_start = offset + int(local_start)
            if group_key is None:
                group_key = key
                group_start = absolute_start
            elif key != group_key:
                if group_key in closed:
                    raise NCMAPSSSchemaError(
                        f"rows for unit/cycle {group_key} are not contiguous"
                    )
                closed.add(group_key)
                ranges.append(
                    (group_start, absolute_start, group_key[0], group_key[1])
                )
                group_key = key
                group_start = absolute_start
            # local_stop is intentionally not used: a group can cross chunks.

    if group_key is not None:
        if group_key in closed:
            raise NCMAPSSSchemaError(
                f"rows for unit/cycle {group_key} are not contiguous"
            )
        ranges.append((group_start, total, group_key[0], group_key[1]))
    return ranges


def _aggregate(values: np.ndarray, method: str) -> np.ndarray:
    values = np.asarray(values, dtype=float)
    if values.ndim != 2 or not np.isfinite(values).all():
        raise NCMAPSSSchemaError("flight telemetry must be a finite 2-D array")
    if method == "median":
        return np.median(values, axis=0)
    if method == "mean":
        return np.mean(values, axis=0)
    raise ValueError("aggregation must be 'median' or 'mean'")


def _build_runs(
    groups: Iterable[tuple[int, int, np.ndarray, np.ndarray, np.ndarray, np.ndarray]],
    *,
    aggregation: str,
) -> list[EngineRun]:
    runs: dict[int, EngineRun] = {}
    eol: dict[int, list[float]] = {}
    health: dict[int, list[tuple[int, float]]] = {}

    for unit, cycle, w, x, hs, rul in groups:
        hs = np.asarray(hs, dtype=float).ravel()
        rul = np.asarray(rul, dtype=float).ravel()
        if not len(w) or len(w) != len(x) or len(w) != len(hs) or len(w) != len(rul):
            raise NCMAPSSSchemaError("flight W/X/hs/RUL row counts must match")
        if not np.isfinite(hs).all() or not np.isfinite(rul).all():
            raise NCMAPSSSchemaError("health state and RUL must be finite")
        if (rul < 0).any():
            raise NCMAPSSSchemaError("RUL must be non-negative")
        if ((hs < 0) | (hs > 1)).any():
            raise NCMAPSSSchemaError("health state must lie in [0, 1]")
        if np.ptp(hs) > 0.1 or np.ptp(rul) > 0.1:
            raise NCMAPSSSchemaError(
                f"unit/cycle {(unit, cycle)} has inconsistent hs or RUL rows"
            )
        run = runs.setdefault(unit, EngineRun(engine_id=unit, onset=None))
        if any(item["cycle"] == cycle for item in run.cycles):
            raise NCMAPSSSchemaError(f"duplicate unit/cycle group {(unit, cycle)}")
        hs_value = float(np.median(hs))
        rul_value = float(np.median(rul))
        run.cycles.append(
            {
                "engine": unit,
                "cycle": cycle,
                "w": _aggregate(w, aggregation),
                "x": _aggregate(x, aggregation),
                "samples": int(len(w)),
                "rul": rul_value,
                "health_state": hs_value,
            }
        )
        eol.setdefault(unit, []).append(cycle + rul_value)
        health.setdefault(unit, []).append((cycle, hs_value))

    for unit, run in runs.items():
        run.cycles.sort(key=lambda item: item["cycle"])
        candidates = np.asarray(eol[unit], dtype=float)
        if candidates.size and np.ptp(candidates) > 0.25:
            raise NCMAPSSSchemaError(
                f"unit {unit} has inconsistent cycle + RUL end-of-life labels"
            )
        run.failure = int(round(float(np.median(candidates))))
        unhealthy = [cycle for cycle, hs in health[unit] if hs < 0.5]
        run.onset = min(unhealthy) if unhealthy else None
    return [runs[unit] for unit in sorted(runs)]


def runs_from_arrays(
    w: np.ndarray,
    x: np.ndarray,
    aux: np.ndarray,
    rul: np.ndarray,
    *,
    aux_names: Iterable[str] = ("unit", "cycle", "Fc", "hs"),
    aggregation: str = "median",
) -> list[EngineRun]:
    """Build cycle-level runs from in-memory arrays (also used by tests)."""
    w = np.asarray(w)
    x = np.asarray(x)
    aux = np.asarray(aux)
    rul = np.asarray(rul).reshape(-1)
    n = len(aux)
    if any(len(array) != n for array in (w, x, rul)):
        raise NCMAPSSSchemaError("W, X_s, A, and Y row counts must match")
    if aux.ndim != 2 or w.ndim != 2 or x.ndim != 2:
        raise NCMAPSSSchemaError("W, X_s, and A must be 2-D")
    names = list(aux_names)
    if len(names) != aux.shape[1]:
        raise NCMAPSSSchemaError("A_var length does not match A columns")
    unit_col, cycle_col, health_col = _aux_columns(names)
    ranges = _array_ranges(aux, unit_col, cycle_col)
    groups = (
        (
            unit,
            cycle,
            w[start:stop],
            x[start:stop],
            aux[start:stop, health_col],
            rul[start:stop],
        )
        for start, stop, unit, cycle in ranges
    )
    return _build_runs(groups, aggregation=aggregation)


def load_h5(
    path: str | Path,
    *,
    split: str = "dev",
    aggregation: str = "median",
    chunk_rows: int = 250_000,
) -> list[EngineRun]:
    """Load one N-CMAPSS split without materializing full W/X arrays."""
    split = split.lower()
    if split not in {"dev", "test"}:
        raise ValueError("split must be 'dev' or 'test'")
    if chunk_rows <= 0:
        raise ValueError("chunk_rows must be positive")
    path = Path(path)
    if not path.is_file():
        raise FileNotFoundError(f"N-CMAPSS HDF5 file does not exist: {path}")
    import h5py
    keys = {
        "w": f"W_{split}",
        "x": f"X_s_{split}",
        "a": f"A_{split}",
        "y": f"Y_{split}",
    }
    with h5py.File(path, "r") as handle:
        missing = [
            name
            for name in (*keys.values(), "A_var", "W_var", "X_s_var")
            if name not in handle
        ]
        if missing:
            raise NCMAPSSSchemaError(f"missing HDF5 dataset(s): {missing}")
        w, x, aux, rul = (handle[keys[name]] for name in ("w", "x", "a", "y"))
        n = int(aux.shape[0])
        if any(int(dataset.shape[0]) != n for dataset in (w, x, rul)):
            raise NCMAPSSSchemaError("W, X_s, A, and Y row counts must match")
        if len(aux.shape) != 2 or len(w.shape) != 2 or len(x.shape) != 2:
            raise NCMAPSSSchemaError("W, X_s, and A must be 2-D")
        aux_names = _names(np.asarray(handle["A_var"]))
        w_names = _names(np.asarray(handle["W_var"]))
        x_names = _names(np.asarray(handle["X_s_var"]))
        if len(aux_names) != aux.shape[1]:
            raise NCMAPSSSchemaError("A_var length does not match A columns")
        if len(w_names) != w.shape[1] or w.shape[1] != 4:
            raise NCMAPSSSchemaError("N-CMAPSS W must have four named columns")
        if len(x_names) != x.shape[1] or x.shape[1] != 14:
            raise NCMAPSSSchemaError("N-CMAPSS X_s must have fourteen named columns")
        unit_col, cycle_col, health_col = _aux_columns(aux_names)
        ranges = _h5_ranges(
            aux,
            unit_col,
            cycle_col,
            chunk_rows=chunk_rows,
        )
        groups = (
            (
                unit,
                cycle,
                np.asarray(w[start:stop]),
                np.asarray(x[start:stop]),
                np.asarray(aux[start:stop, health_col]),
                np.asarray(rul[start:stop]),
            )
            for start, stop, unit, cycle in ranges
        )
        return _build_runs(groups, aggregation=aggregation)
