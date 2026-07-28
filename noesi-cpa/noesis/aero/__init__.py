# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""aero — the DRIFT monitor, N-CMAPSS shaped.

A worked instance of the noesis DRIFT pattern: a fixed persistence core
(consistency_check -> drift_tracker -> judge -> alerter) plus two BLANK domain
organs (``ncmapss_reader`` + ``healthy_baseline``). The core never knows it is
watching a jet engine; another DRIFT domain can supply its own reader and
expectation policy. Pairwise CLASH domains use the separate seam host.

The pure classes here (``HealthyBaseline``, ``NaiveBaseline``, ``DriftMonitor``,
the synthetic fleet) carry all the logic and run with no download and no uxok,
so the falsifiable first result is a number you can defend today. The uxok
organs under ``aero/plugins/`` wrap these same classes — zero logic is
duplicated — to make the monitor a living, hot-swappable organism.
"""

from noesis.aero.baseline import HealthyBaseline, NaiveBaseline
from noesis.aero.monitor import DriftMonitor, EngineResult
from noesis.aero.ncmapss import NCMAPSSSchemaError, load_h5, runs_from_arrays
from noesis.aero.synthetic import COND_NAMES, SENSOR_NAMES, EngineRun, generate_fleet

__all__ = [
    "COND_NAMES",
    "SENSOR_NAMES",
    "DriftMonitor",
    "EngineResult",
    "EngineRun",
    "HealthyBaseline",
    "NaiveBaseline",
    "NCMAPSSSchemaError",
    "generate_fleet",
    "load_h5",
    "runs_from_arrays",
]
