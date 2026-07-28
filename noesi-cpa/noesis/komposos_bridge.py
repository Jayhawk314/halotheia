# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""Optional adapter: back the workspace with a real KOMPOSOS-V ``Category``.

KOMPOSOS-SILICON is not pip-installable; it expects its repo root on
``sys.path`` (absolute ``core.*`` imports). ``load_category_graph`` does that
insertion, imports the engine, and wraps it in the same duck-typed surface as
``MiniGraph`` so every plugin stays backend-agnostic.

Anything that fails here (missing repo, missing numpy, API drift) raises
``KomposorUnavailable``; the workspace plugin catches it and falls back to
``MiniGraph`` with a warning — the loop never dies for want of the big engine.
"""

from __future__ import annotations

import sys
from pathlib import Path

from noesis.graphstore import Edge, EdgeKey, MiniGraph, TRANSITIVE_RELATIONS


class KomposorUnavailable(RuntimeError):
    """The KOMPOSOS-V engine could not be imported or constructed."""


class CategoryGraph:
    """MiniGraph-compatible facade over ``core.category.Category``.

    Keeps a MiniGraph shadow index for the queries KOMPOSOS answers
    differently (keyed lookup, gap scan), writing through to the Category so
    the real engine's persistence and hooks see every kept edge.
    """

    def __init__(self, category, persistent: bool = True) -> None:  # noqa: ANN001 — foreign type
        self._category = category
        self._persistent = persistent
        self._shadow = MiniGraph()
        self._object_cls, self._morphism_cls = _komposos_types()
        for mor in category.morphisms():
            self._shadow.add_edge(
                Edge(
                    source=mor.source,
                    target=mor.target,
                    relation=mor.name,
                    confidence=float(mor.confidence),
                    provenance=getattr(mor, "provenance", "komposos"),
                )
            )

    # -- mutation (write-through) -----------------------------------------
    def add_object(self, name: str) -> None:
        if self._persistent and not self._shadow.has_object(name):
            self._category.add_object(self._object_cls(name=name, provenance="noesis"))
        self._shadow.add_object(name)

    def add_edge(self, edge: Edge) -> None:
        self.add_object(edge.source)
        self.add_object(edge.target)
        if self._persistent and not self._shadow.has_edge(*edge.key):
            self._category.add_morphism(
                self._morphism_cls(
                    name=edge.relation,
                    source=edge.source,
                    target=edge.target,
                    confidence=edge.confidence,
                    provenance=edge.provenance,
                )
            )
        self._shadow.add_edge(edge)

    def reachable_from(
        self, sources: set[str], max_length: int = 10
    ) -> dict[str, float]:
        """Composition closure: nodes reachable from ``sources`` and their best
        enriched weight (multiplicative quantale). One multi-source BFS over the
        category graph — O(V+E) — the scalable form of asking ``find_paths`` for
        every (source, target) pair. Semantics match: a target is reachable iff a
        composable spine of morphisms connects some source to it within
        ``max_length`` hops.
        """
        from collections import defaultdict, deque

        # Build forward adjacency once (O(E)); MiniGraph.edges_from scans all edges,
        # so calling it per node would reintroduce O(V*E).
        adjacency: dict[str, list[tuple[str, float]]] = defaultdict(list)
        for edge in self._shadow.edges():
            adjacency[edge.source].append((edge.target, edge.confidence))

        best: dict[str, float] = {}
        queue: deque[tuple[str, float, int]] = deque()
        for source in sources:
            if self._shadow.has_object(source):
                best[source] = 1.0
                queue.append((source, 1.0, 0))
        while queue:
            node, weight, depth = queue.popleft()
            if depth >= max_length:
                continue
            for target, confidence in adjacency.get(node, ()):
                new_weight = weight * confidence
                if new_weight > best.get(target, -1.0):
                    best[target] = new_weight
                    queue.append((target, new_weight, depth + 1))
        return best

    def remove_edge(self, key: EdgeKey) -> bool:
        # KOMPOSOS keeps its own rollback ledger; noesis only retracts from
        # the live view it reasons over.
        return self._shadow.remove_edge(key)

    # -- queries (delegated to the shadow index) ---------------------------
    def objects(self) -> set[str]:
        return self._shadow.objects()

    def edges(self) -> list[Edge]:
        return self._shadow.edges()

    def has_object(self, name: str) -> bool:
        return self._shadow.has_object(name)

    def has_edge(self, source: str, target: str, relation: str) -> bool:
        return self._shadow.has_edge(source, target, relation)

    def get_edge(self, source: str, target: str, relation: str) -> Edge | None:
        return self._shadow.get_edge(source, target, relation)

    def edges_from(self, source: str, relation: str | None = None) -> list[Edge]:
        return self._shadow.edges_from(source, relation)

    def native_paths(self, source: str, target: str, max_length: int = 10):
        """Run KOMPOSOS' real categorical path enumeration."""
        return self._category.find_paths(source, target, max_length=max_length)

    def native_morphisms_from(self, source: str):
        """Return morphisms from the underlying KOMPOSOS category."""
        return self._category.morphisms_from(source)

    def native_morphisms_to(self, target: str):
        """Return morphisms into target from the KOMPOSOS category."""
        return self._category.morphisms_to(target)

    def two_hop_gaps(self, relations: frozenset[str] = TRANSITIVE_RELATIONS) -> list[dict]:
        return self._shadow.two_hop_gaps(relations)

    def transitive_closure(
        self, relations: frozenset[str] = TRANSITIVE_RELATIONS
    ) -> set[EdgeKey]:
        return self._shadow.transitive_closure(relations)

    def to_dict(self) -> dict:
        return self._shadow.to_dict()

    def save_json(self, path: str | Path) -> None:
        self._shadow.save_json(path)


def _komposos_types():
    try:
        from core.types import Morphism, Object  # type: ignore[import-not-found]
    except ImportError as exc:  # pragma: no cover — depends on host machine
        raise KomposorUnavailable(f"KOMPOSOS types not importable: {exc}") from exc
    return Object, Morphism


def load_category_graph(
    komposos_root: str, db_path: str = ":memory:", *, persistent: bool = True
) -> CategoryGraph:
    """Import KOMPOSOS-V from ``komposos_root`` and wrap a fresh Category.

    ``persistent=False`` skips write-through to the SQLite-backed engine and reasons
    over the in-memory category graph only — the right mode for a stateless audit
    pass, where persistence and hooks add cost (and datetime-adapter warnings) with
    no benefit. The composition/reachability queries are identical either way.
    """
    root = Path(komposos_root)
    if not (root / "core" / "category.py").exists():
        raise KomposorUnavailable(f"no KOMPOSOS core at {root}")
    if str(root) not in sys.path:
        sys.path.insert(0, str(root))
    try:
        from core.category import Category  # type: ignore[import-not-found]
    except ImportError as exc:
        raise KomposorUnavailable(f"KOMPOSOS import failed: {exc}") from exc
    try:
        category = Category(name="noesis", db_path=db_path)
    except Exception as exc:  # noqa: BLE001 — foreign engine, any failure means fallback
        raise KomposorUnavailable(f"Category construction failed: {exc}") from exc
    return CategoryGraph(category, persistent=persistent)
