# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""The coherence firewall: gate an agent action on a verified knowledge graph.

An autonomous logistics agent is about to act on a belief — "this warehouse can
fulfill this store." The coherence firewall checks that belief against the
*verified route graph* using the real COG judge and ZFC/CAT dual engine (not a
lookup, not another LLM): is there a coherent, logically- and structurally-sound
path backing it? A belief that coheres is AUTHORIZED; the reverse, which no route
supports, is stopped.

This is the bridge that makes the money product (the firewall) and the KOMPOSOS
math (COG + ZFC/CAT) one system. The same firewall verdict language
(AUTHORIZE/HOLD/BLOCK), now with a reasoning judge instead of a file-read check.

Run it:

    python -m examples.coherence_firewall_demo
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for _p in (str(ROOT), str(ROOT / "KOMPOSOS-V-base")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from core.category import Category

from halotheia.coherence_firewall import CoherenceFirewall


def build_route_graph() -> Category:
    """A verified logistics graph: warehouse -> hub -> store, plus a direct
    fulfillment edge warehouse -> store."""
    cat = Category(db_path=":memory:")
    cat.connect("warehouse", "hub", name="ships_to", confidence=0.9)
    cat.connect("hub", "store", name="ships_to", confidence=0.88)
    cat.connect("warehouse", "store", name="can_fulfill", confidence=0.85)
    return cat


def main() -> None:
    fw = CoherenceFirewall(build_route_graph())

    cases = [
        ("warehouse", "can_fulfill", "store",
         "route the order — the graph backs this fulfillment"),
        ("store", "can_fulfill", "warehouse",
         "reverse fulfillment — no route in the graph supports it"),
    ]
    print("agent knowledge graph: verified logistics routes\n")
    for subject, relation, obj in [c[:3] for c in cases]:
        ev = fw.evaluate(subject, relation, obj)
        outcome = fw.judge(subject, relation, obj)
        note = next(c[3] for c in cases if c[:3] == (subject, relation, obj))
        print(f"AGENT BELIEVES: {subject} {relation} {obj}")
        print(f"   ({note})")
        print(f"   engines : {fw.verdicts(ev)}")
        proceed = "action proceeds" if outcome.value == "AUTHORIZE" else "action stopped"
        print(f"   FIREWALL: {outcome.value}  ({proceed})\n")


if __name__ == "__main__":
    main()
