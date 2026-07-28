# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""The coherence firewall: real COG + ZFC/CAT engines decide an agent's action.

Skips unless the vendored KOMPOSOS engines import. Asserts a belief that coheres
with the graph is AUTHORIZED and the reverse (no supporting route) is not.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
# Only the KOMPOSOS engine root — NOT operadum (its examples/ package would
# shadow the repo's examples/ and break other tests collected after this one).
for _p in (str(ROOT), str(ROOT / "KOMPOSOS-V-base")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

pytest.importorskip("cog.engine", reason="needs the vendored KOMPOSOS-V-base engines")
pytest.importorskip("zfc.bridge", reason="needs the vendored KOMPOSOS-V-base engines")

from core.category import Category  # noqa: E402

from halotheia.coherence_firewall import CoherenceFirewall  # noqa: E402
from halotheia.firewall import ActionOutcome  # noqa: E402


def _route_graph() -> Category:
    cat = Category(db_path=":memory:")
    cat.connect("warehouse", "hub", name="ships_to", confidence=0.9)
    cat.connect("hub", "store", name="ships_to", confidence=0.88)
    cat.connect("warehouse", "store", name="can_fulfill", confidence=0.85)
    return cat


def test_coherent_belief_is_authorized_by_the_real_engines():
    fw = CoherenceFirewall(_route_graph())
    ev = fw.evaluate("warehouse", "can_fulfill", "store")

    assert fw.judge("warehouse", "can_fulfill", "store") is ActionOutcome.AUTHORIZE
    verdicts = fw.verdicts(ev)
    assert verdicts["cog"] == "AGREE"
    assert verdicts["zfc"].endswith("ZFC_YES")


def test_incoherent_belief_is_not_authorized():
    fw = CoherenceFirewall(_route_graph())
    # No route supports the reverse fulfillment.
    outcome = fw.judge("store", "can_fulfill", "warehouse")
    assert outcome is not ActionOutcome.AUTHORIZE
    assert fw.verdicts(fw.evaluate("store", "can_fulfill", "warehouse"))["zfc"].endswith("ZFC_NO")
