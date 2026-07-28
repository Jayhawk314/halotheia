# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""Workspace — the Global Workspace: one shared graph every organ reads and writes.

Provides the ``workspace`` capability. Backend is ``MiniGraph`` by default; set
``backend="komposos"`` (plus ``komposos_root``) to write through to a real
KOMPOSOS-V ``Category``. All mutations are synchronous (no await inside), so
under cooperative asyncio each write is atomic.

State survives hot reload via ``get_state``/``restore_state`` — the graph is
carried across the swap, then saved to ``save_path`` on stop.
"""

from __future__ import annotations

import logging
from pathlib import Path

from uxok import ConfigField, Plugin

from noesis.graphstore import Edge, MiniGraph

logger = logging.getLogger(__name__)


class Workspace(Plugin):
    """Owns the graph; exposes read/write to the other cognition organs."""

    def __init__(self) -> None:
        super().__init__(
            name="workspace",
            provides={"workspace"},
            events_published={"workspace.edge_added"},
            config_schema={
                "seed_path": ConfigField(str, "", "JSON seed graph to load on cold boot"),
                "save_path": ConfigField(str, "", "where to save the graph on stop ('' = don't)"),
                "backend": ConfigField(str, "mini", "'mini' or 'komposos'"),
                "komposos_root": ConfigField(str, "", "KOMPOSOS-V repo root for backend='komposos'"),
            },
        )
        self._graph: MiniGraph | None = None
        self._restored: dict | None = None

    async def on_start(self) -> None:
        if self._restored is not None:  # hot reload carried the live graph over
            self._graph = MiniGraph.from_dict(self._restored)
            self._restored = None
            logger.info("workspace: restored %d edges across reload", len(self._graph.edges()))
            return
        self._graph = self._build_backend()
        seed = self.config("seed_path")
        if seed:
            for raw_edge in MiniGraph.from_json(seed).edges():
                self._graph.add_edge(raw_edge)
            logger.info("workspace: seeded %d edges from %s", len(self._graph.edges()), seed)

    def _build_backend(self):
        if self.config("backend") == "komposos":
            from noesis.komposos_bridge import KomposorUnavailable, load_category_graph

            try:
                graph = load_category_graph(self.config("komposos_root"))
                logger.info("workspace: backed by KOMPOSOS-V Category")
                return graph
            except KomposorUnavailable as exc:
                logger.warning("workspace: %s — falling back to MiniGraph", exc)
        return MiniGraph()

    async def on_stop(self) -> None:
        save_path = self.config("save_path")
        if save_path and self._graph is not None:
            Path(save_path).parent.mkdir(parents=True, exist_ok=True)
            self._graph.save_json(save_path)

    # -- state continuity across hot reload --------------------------------
    async def get_state(self) -> dict:
        return self._graph.to_dict() if self._graph is not None else {}

    async def restore_state(self, state: dict) -> None:
        if state:
            self._restored = state

    # -- the capability surface (synchronous reads, one async write) -------
    def objects(self) -> set[str]:
        return self._graph.objects()

    def edges(self) -> list[Edge]:
        return self._graph.edges()

    def has_edge(self, source: str, target: str, relation: str) -> bool:
        return self._graph.has_edge(source, target, relation)

    def get_edge(self, source: str, target: str, relation: str) -> Edge | None:
        return self._graph.get_edge(source, target, relation)

    def has_object(self, name: str) -> bool:
        return self._graph.has_object(name)

    def edges_from(self, source: str, relation: str | None = None) -> list[Edge]:
        return self._graph.edges_from(source, relation)

    def two_hop_gaps(self) -> list[dict]:
        return self._graph.two_hop_gaps()

    async def write_edge(self, edge: Edge) -> None:
        """The single write door. Only memory (the honesty gate) should call it."""
        self._graph.add_edge(edge)
        await self.emit(
            "workspace.edge_added",
            {"edge": [edge.source, edge.target, edge.relation], "provenance": edge.provenance},
        )
