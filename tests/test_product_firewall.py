# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""The product: the unified Firewall — grounding by default, coherence on demand."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from halotheia.firewall import ActionOutcome, Firewall


def test_grounding_path_needs_no_graph_and_no_tokens(tmp_path):
    fw = Firewall(ledger_path=str(tmp_path / "a.jsonl"))
    # Unverified belief -> HOLD.
    assert fw.check("refund o1", "o1 was returned",
                    subject="o1", relation="return_status", obj="returned",
                    refers_to=["returns://o1"]) is ActionOutcome.HOLD
    # After a real observation -> AUTHORIZE.
    fw.observe("api", "returns://o1", "return CONFIRMED")
    assert fw.check("refund o1", "o1 was returned",
                    subject="o1", relation="return_status", obj="returned",
                    refers_to=["returns://o1"]) is ActionOutcome.AUTHORIZE
    assert fw.ledger_ok() is True


def test_high_stakes_escalates_to_the_coherence_court(tmp_path):
    kroot = str(ROOT / "KOMPOSOS-V-base")
    if kroot not in sys.path:
        sys.path.insert(0, kroot)
    pytest.importorskip("cog.engine", reason="needs the vendored KOMPOSOS engines")
    pytest.importorskip("zfc.bridge", reason="needs the vendored KOMPOSOS engines")
    from core.category import Category

    cat = Category(db_path=":memory:")
    cat.connect("warehouse", "hub", name="ships_to", confidence=0.9)
    cat.connect("hub", "store", name="ships_to", confidence=0.88)
    cat.connect("warehouse", "store", name="can_fulfill", confidence=0.85)

    fw = Firewall(ledger_path=str(tmp_path / "a.jsonl"), knowledge_graph=cat)
    # High-stakes belief that coheres with the verified graph -> AUTHORIZE via COG+ZFC.
    assert fw.check("fulfill", "warehouse can_fulfill store",
                    subject="warehouse", relation="can_fulfill", obj="store",
                    high_stakes=True) is ActionOutcome.AUTHORIZE
    # The reverse, which no route supports -> not authorized.
    assert fw.check("fulfill", "store can_fulfill warehouse",
                    subject="store", relation="can_fulfill", obj="warehouse",
                    high_stakes=True) is not ActionOutcome.AUTHORIZE
