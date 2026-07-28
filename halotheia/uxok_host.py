# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""Optional uxok shell around the deterministic wiring laboratory.

Importing Halotheia never imports uxok. This module requires Python 3.12 and
uxok 0.1.0; pinning is intentional while uxok's public API is pre-1.0.
"""

from __future__ import annotations

from typing import Any

try:
    from uxok import Plugin, event
except ImportError as exc:  # pragma: no cover - exercised only without the optional extra
    raise ImportError("halotheia.uxok_host requires the 'uxok' optional dependency") from exc

from .contracts import ClaimEnvelope


class WiringLabPlugin(Plugin):
    """Expose one lab configuration as a hot-swappable uxok capability."""

    def __init__(self, lab: Any = None, wiring: Any = None, name: str = "halotheia_lab") -> None:
        super().__init__(
            name=name,
            version="0.1.0",
            provides={"halotheia.wiring_lab"},
            events_published={"halotheia.decision"},
        )
        self.lab = lab
        self.wiring = wiring

    async def get_state(self) -> dict[str, Any]:
        # uxok transfers state in-process, so the live engine adapters can cross
        # a source-level reload without being re-created or serialized.
        return {"lab": self.lab, "wiring": self.wiring}

    async def restore_state(self, state: dict[str, Any]) -> None:
        self.lab = state.get("lab")
        self.wiring = state.get("wiring")

    async def evaluate(self, claim: ClaimEnvelope):
        if self.lab is None or self.wiring is None:
            raise RuntimeError("wiring lab plugin has not been configured or restored")
        evaluation = self.lab.evaluate(claim, self.wiring)
        await self.emit("halotheia.decision", evaluation)
        return evaluation


class ClaimRouterPlugin(Plugin):
    """Turn submitted-claim events into decision events via the current lab."""

    def __init__(self) -> None:
        super().__init__(
            name="halotheia_router",
            requires={"halotheia.wiring_lab"},
            events_published={"halotheia.decision"},
        )

    async def on_start(self) -> None:
        self.lab = await self.get_capability("halotheia.wiring_lab")

    @event("halotheia.claim.submitted")
    async def route(self, ev: Any) -> None:
        claim = ev.data if isinstance(ev.data, ClaimEnvelope) else ClaimEnvelope(**ev.data)
        await self.lab.evaluate(claim)
