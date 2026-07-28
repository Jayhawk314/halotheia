# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""One-class uxok source file for real zero-downtime wiring-policy reloads."""

from __future__ import annotations

from typing import Any

from uxok import Plugin

from halotheia.contracts import ClaimEnvelope


class HalotheiaWiringPlugin(Plugin):
    """Hot-swappable shell whose live lab and engine instances cross reloads."""

    def __init__(self, lab: Any = None, wiring: Any = None) -> None:
        super().__init__(
            name="halotheia_wiring",
            version="0.1.0",
            provides={"halotheia.wiring_lab"},
            events_published={"halotheia.decision"},
        )
        self.lab = lab
        self.wiring = wiring

    async def get_state(self) -> dict[str, Any]:
        return {"lab": self.lab, "wiring": self.wiring}

    async def restore_state(self, state: dict[str, Any]) -> None:
        self.lab = state.get("lab")
        self.wiring = state.get("wiring")

    async def evaluate(self, claim: ClaimEnvelope):
        if self.lab is None or self.wiring is None:
            raise RuntimeError("Halotheia wiring plugin has not been configured or restored")
        evaluation = self.lab.evaluate(claim, self.wiring)
        await self.emit("halotheia.decision", evaluation)
        return evaluation
