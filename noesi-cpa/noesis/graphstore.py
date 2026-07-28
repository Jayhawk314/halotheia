# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""The graph substrate: edges with confidence and provenance, plus closure math.

This is mechanism, not policy. Which gaps matter, what counts as evidence, and
what earns persistence are decided by the plugins (observer / judge / memory).
The store only holds objects and edges, answers path queries, and serializes.

``MiniGraph`` is the built-in backend. ``noesis.komposos_bridge`` provides the
same duck-typed surface over a real KOMPOSOS-V ``Category`` when available.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field, replace
from pathlib import Path

# Relations that compose with themselves: A -r-> B -r-> C entails A -r-> C.
TRANSITIVE_RELATIONS = frozenset({"is_a", "part_of", "causes", "located_in"})

EdgeKey = tuple[str, str, str]


@dataclass(frozen=True)
class Edge:
    source: str
    target: str
    relation: str
    confidence: float
    provenance: str = "seed"  # "seed" or the proposer that earned persistence
    tick: int = 0  # kernel tick at persistence time (0 for seed edges)

    @property
    def key(self) -> EdgeKey:
        return (self.source, self.target, self.relation)


@dataclass
class MiniGraph:
    """In-memory graph with JSON round-trip. All mutations are synchronous."""

    _objects: set[str] = field(default_factory=set)
    _edges: dict[EdgeKey, Edge] = field(default_factory=dict)

    # -- mutation ---------------------------------------------------------
    def add_object(self, name: str) -> None:
        self._objects.add(name)

    def add_edge(self, edge: Edge) -> None:
        self._objects.add(edge.source)
        self._objects.add(edge.target)
        self._edges[edge.key] = edge

    def remove_edge(self, key: EdgeKey) -> bool:
        return self._edges.pop(key, None) is not None

    # -- queries ----------------------------------------------------------
    def objects(self) -> set[str]:
        return set(self._objects)

    def edges(self) -> list[Edge]:
        return list(self._edges.values())

    def has_object(self, name: str) -> bool:
        return name in self._objects

    def has_edge(self, source: str, target: str, relation: str) -> bool:
        return (source, target, relation) in self._edges

    def get_edge(self, source: str, target: str, relation: str) -> Edge | None:
        return self._edges.get((source, target, relation))

    def edges_from(self, source: str, relation: str | None = None) -> list[Edge]:
        return [
            e
            for e in self._edges.values()
            if e.source == source and (relation is None or e.relation == relation)
        ]

    def two_hop_gaps(self, relations: frozenset[str] = TRANSITIVE_RELATIONS) -> list[dict]:
        """Missing direct edges implied by 2-hop same-relation paths.

        Each gap cites the two supporting edges as evidence — the proposal a
        gap invites must be groundable in edges that exist right now.
        """
        gaps: list[dict] = []
        for first in self._edges.values():
            if first.relation not in relations:
                continue
            for second in self.edges_from(first.target, first.relation):
                if second.target == first.source:  # would be a self-loop
                    continue
                if self.has_edge(first.source, second.target, first.relation):
                    continue
                gaps.append(
                    {
                        "source": first.source,
                        "target": second.target,
                        "relation": first.relation,
                        "via": first.target,
                        "evidence": [list(first.key), list(second.key)],
                    }
                )
        return gaps

    def transitive_closure(
        self, relations: frozenset[str] = TRANSITIVE_RELATIONS
    ) -> set[EdgeKey]:
        """All edges entailed by iterating the 2-hop rule to a fixed point.

        Ground truth for the scoreboard: what a sound, complete loop should
        recover — no more, no less.
        """
        shadow = MiniGraph()
        for e in self._edges.values():
            shadow.add_edge(e)
        seen = set(shadow._edges)
        while True:
            new = [g for g in shadow.two_hop_gaps(relations)]
            if not new:
                break
            for g in new:
                shadow.add_edge(
                    Edge(g["source"], g["target"], g["relation"], 0.0, provenance="closure")
                )
        return set(shadow._edges) - seen

    # -- serialization ----------------------------------------------------
    def to_dict(self) -> dict:
        return {
            "objects": sorted(self._objects),
            "edges": [asdict(e) for e in self._edges.values()],
        }

    @classmethod
    def from_dict(cls, data: dict) -> MiniGraph:
        graph = cls()
        for name in data.get("objects", []):
            graph.add_object(name)
        for raw in data.get("edges", []):
            graph.add_edge(Edge(**raw))
        return graph

    @classmethod
    def from_json(cls, path: str | Path) -> MiniGraph:
        return cls.from_dict(json.loads(Path(path).read_text(encoding="utf-8")))

    def save_json(self, path: str | Path) -> None:
        Path(path).write_text(json.dumps(self.to_dict(), indent=2), encoding="utf-8")


def strip_provenance(graph: MiniGraph, provenance: str) -> list[Edge]:
    """Remove and return every edge with the given provenance (scoreboard helper)."""
    removed = [e for e in graph.edges() if e.provenance == provenance]
    for e in removed:
        graph.remove_edge(e.key)
    return removed


def reseed(edge: Edge) -> Edge:
    """A copy of ``edge`` marked as seed data (scoreboard helper)."""
    return replace(edge, provenance="seed", tick=0)
