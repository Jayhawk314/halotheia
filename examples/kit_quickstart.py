# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""Two brand-new domains in a handful of lines each, using the kit.

    python -m examples.kit_quickstart

The point: standing up domain #10 is filling in a check, not hand-rolling a gate.
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from halotheia.contracts import Capability, ClaimEnvelope
from halotheia.kit import (
    contradicts,
    court,
    gate,
    membership_check,
    rule_check,
    supports,
    tally,
)
from halotheia.wirings import CouncilWiring


def show(title, lab, cases):
    print(f"\n{title}")
    for label, ctx in cases:
        claim = ClaimEnvelope.create(text=label, subject=ctx.get("_subject"), context=ctx)
        print(f"  {label:<44} -> {lab.evaluate(claim, CouncilWiring()).decision.state.value.upper()}")


def main():
    # Domain A — food-origin certification (set membership, one line of logic).
    CERTIFIED = {"farm-7", "farm-12"}
    origin = court(
        [gate("origin_registry", Capability.GROUNDING, membership_check(
            items_key="farms", approved=lambda f: f in CERTIFIED, known=lambda f: f.startswith("farm-")))],
        required=(Capability.GROUNDING,))
    show("Food-origin certification (new domain, ~4 lines):", origin, [
        ("all farms certified", {"farms": ["farm-7", "farm-12"]}),
        ("an uncertified certified-format farm", {"farms": ["farm-7", "farm-99"]}),
        ("an unknown-format supplier", {"farms": ["farm-7", "co-op-x"]}),
    ])

    # Domain B — API access grant (a policy rule with honest refusal).
    grant = court(
        [gate("scope_rule", Capability.LOGIC, rule_check(
            record_key="request", required_fields=("role", "scope"),
            rule=lambda r: r["scope"] in {"read"} or r["role"] == "admin"))],
        required=(Capability.LOGIC,))
    show("API access grant (new domain, ~4 lines):", grant, [
        ("reader asks for read", {"request": {"role": "reader", "scope": "read"}}),
        ("reader asks for write", {"request": {"role": "reader", "scope": "write"}}),
        ("request missing its scope", {"request": {"role": "reader"}}),  # honest refusal
    ])

    # The court answers all four wirings identically, for free.
    claim = ClaimEnvelope.create(text="all farms certified", context={"farms": ["farm-7"]})
    print("\nfour wirings agree:", tally(origin, [claim]))


if __name__ == "__main__":
    main()
