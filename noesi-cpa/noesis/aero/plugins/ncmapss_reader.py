# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""ncmapss_reader — BLANK organ #1: turns raw flight data into a live stream.

The only aerospace-aware ingest organ. Real N-CMAPSS files contain many 1 Hz
rows per flight; the reader groups by the named A_var unit/cycle columns and
emits one median/mean flight summary per heartbeat as ``aero.cycle``, carrying
only ``w`` (flight conditions) and ``x``
(sensors) — everything a real monitor could see — plus engine/cycle ids. The
ground-truth onset/failure ride along under ``truth`` for the alerter to grade
against; nothing downstream of the baseline is allowed to read them.

Source is config: point ``h5_path`` at a downloaded N-CMAPSS ``.h5`` (read via
h5py) or leave it blank to stream the synthetic run-to-failure fleet, so the
loop runs with no download. Engine boundaries are announced so per-engine organs
can reset. When the fleet is exhausted it emits ``aero.stream_end`` once.
"""

from __future__ import annotations

import logging

from uxok import ConfigField, Plugin

from noesis.aero.ncmapss import load_h5
from noesis.aero.synthetic import generate_fleet

logger = logging.getLogger(__name__)


class NCMAPSSReader(Plugin):
    """Streams flight cycles onto the bus, one per heartbeat."""

    def __init__(self) -> None:
        super().__init__(
            name="ncmapss_reader",
            provides={"flight_stream"},
            events_published={
                "aero.engine_start", "aero.cycle", "aero.engine_end", "aero.stream_end",
            },
            config_schema={
                "h5_path": ConfigField(str, "", "N-CMAPSS .h5 file ('' = synthetic fleet)"),
                "split": ConfigField(str, "dev", "N-CMAPSS split: dev or test"),
                "aggregation": ConfigField(
                    str, "median", "flight summary: median or mean"
                ),
                "chunk_rows": ConfigField(
                    int, 250_000, "A rows scanned per HDF5 chunk"
                ),
                "n_engines": ConfigField(int, 6, "synthetic fleet size when h5_path is blank"),
                "seed": ConfigField(int, 7, "synthetic fleet seed"),
                "interval_ticks": ConfigField(int, 1, "heartbeats between emitted cycles"),
            },
        )
        self._fleet: list = []
        self._ei = 0   # engine index
        self._ci = -1  # cycle index within engine (-1 = need engine_start)

    async def on_start(self) -> None:
        h5_path = self.config("h5_path")
        if h5_path:
            self._fleet = self._load_h5(h5_path)
        else:
            self._fleet = generate_fleet(
                n_engines=self.config("n_engines"), seed=self.config("seed")
            )
        self._interval = max(1, self.config("interval_ticks"))
        await self.register_hook("aero.read", self._read)
        self.hook("aero.read", at_tick=self.core.tick + self._interval)

    async def get_state(self) -> dict:
        return {"ei": self._ei, "ci": self._ci}

    async def restore_state(self, state: dict) -> None:
        self._ei = state.get("ei", 0)
        self._ci = state.get("ci", -1)

    def _load_h5(self, path: str) -> list:
        return load_h5(
            path,
            split=self.config("split"),
            aggregation=self.config("aggregation"),
            chunk_rows=self.config("chunk_rows"),
        )

    async def _read(self) -> None:
        if self._ei >= len(self._fleet):
            await self.emit("aero.stream_end", {"engines": len(self._fleet)})
            return  # done — do not re-arm
        run = self._fleet[self._ei]
        if self._ci < 0:
            await self.emit("aero.engine_start", {"engine": run.engine_id})
            self._ci = 0
        cyc = run.cycles[self._ci]
        await self.emit(
            "aero.cycle",
            {
                "engine": run.engine_id,
                "cycle": cyc["cycle"],
                "w": cyc["w"],
                "x": cyc["x"],
                "truth": {"onset": run.onset, "failure": run.failure},
            },
        )
        self._ci += 1
        if self._ci >= len(run.cycles):
            await self.emit("aero.engine_end", {"engine": run.engine_id})
            self._ei += 1
            self._ci = -1
        self.hook("aero.read", at_tick=self.core.tick + self._interval)
