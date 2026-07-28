# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""healthy_baseline — BLANK organ #2: Thing B, and the consistency check.

Holds one ``HealthyBaseline`` per engine. While an engine is in its early
reference window it buffers cycles; once it has enough it fits the flight-
condition-matched model and, from then on, turns each incoming cycle into a
per-sensor z-gap (actual vs healthy-expected, over the healthy wobble) emitted
as ``aero.expectation``. When the baseline refuses (the engine is flying
something it never flew while healthy) it says so honestly instead of guessing.

All logic is the pure ``HealthyBaseline`` from ``aero.baseline`` — this organ is
only the wiring. Swap it for a different Thing B (a physics model, a fleet
model) and the fixed drift/judge core downstream never notices.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

import numpy as np

from uxok import ConfigField, Plugin, event

from noesis.aero.baseline import HealthyBaseline

if TYPE_CHECKING:
    from uxok.protocols import Event as EventType

logger = logging.getLogger(__name__)


class HealthyBaselineOrgan(Plugin):
    """Per-engine matched expectation -> per-sensor consistency gap."""

    def __init__(self) -> None:
        super().__init__(
            name="healthy_baseline",
            requires={"flight_stream"},
            events_published={"aero.expectation"},
            config_schema={
                "n_ref": ConfigField(int, 120, "early reference cycles used to fit Thing B"),
                "refuse_mahalanobis": ConfigField(
                    float, 3.5, "condition distance beyond which the baseline refuses"
                ),
            },
        )
        self._models: dict[int, HealthyBaseline] = {}
        self._buffers: dict[int, list] = {}

    async def on_start(self) -> None:
        self._n_ref = self.config("n_ref")

    @event("aero.engine_start")
    async def _reset(self, ev: EventType) -> None:
        eng = ev.data["engine"]
        self._buffers[eng] = []
        self._models.pop(eng, None)

    @event("aero.cycle")
    async def _on_cycle(self, ev: EventType) -> None:
        eng = ev.data["engine"]
        w, x = np.asarray(ev.data["w"]), np.asarray(ev.data["x"])
        buf = self._buffers.setdefault(eng, [])

        # Still learning this engine's early reference response: buffer, then fit.
        if eng not in self._models:
            buf.append((w, x))
            if len(buf) >= self._n_ref:
                model = HealthyBaseline(
                    n_ref=self._n_ref, refuse_mahalanobis=self.config("refuse_mahalanobis")
                )
                model.fit(np.array([b[0] for b in buf]), np.array([b[1] for b in buf]))
                self._models[eng] = model
            return

        prediction = self._models[eng].predict(w)
        if prediction is None:
            await self.emit(
                "aero.expectation",
                {"engine": eng, "cycle": ev.data["cycle"], "refused": True,
                 "truth": ev.data.get("truth")},
            )
            return
        expected, wobble = prediction
        gap = (x - expected) / wobble
        await self.emit(
            "aero.expectation",
            {
                "engine": eng,
                "cycle": ev.data["cycle"],
                "refused": False,
                "gap": gap.tolist(),
                "score": float(np.abs(gap).max()),
                "truth": ev.data.get("truth"),
            },
        )
