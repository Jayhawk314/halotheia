# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""The epistemic firewall for autonomous agents — a worked scenario.

Every guardrail on the market today answers one question: *is this action
permitted?* — budget caps, tool-eligibility, permission policy. None of them
check the **belief the action rests on**. A budget cap will happily let an agent
that is *allowed* to issue refunds issue one for a return that never happened.

This runs a customer-ops agent through the firewall (``halotheia.firewall``):

  * grounded in a real access/execution receipt        -> AUTHORIZE the action
  * asserted but never actually verified (HOLLOW)       -> HOLD for a human
  * contradicts something already established as true    -> BLOCK the action

The judge is deterministic (never another LLM), and every decision is sealed
into a hash-chained, tamper-evident ledger.

Run it:

    python -m examples.agent_firewall
"""

from __future__ import annotations

import sys
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from halotheia.firewall import ActionOutcome
from halotheia.firewall import AgentFirewall as _AgentFirewall


class AgentFirewall(_AgentFirewall):
    """The package firewall plus a narrated ``gate`` for the demo/tests."""

    def gate(self, action: str, belief: str, **kwargs) -> ActionOutcome:
        outcome = self.judge(belief, **kwargs)
        assessment = next(e for e in reversed(self.session.state.ledger)
                          if e.get("type") == "assessment")
        verdicts = assessment.get("verdicts", {})
        print(f"AGENT WANTS TO: {action}")
        print(f"   belief   : \"{belief}\"")
        print(f"   court    : {verdicts}")
        print(f"   FIREWALL : {outcome.value}  "
              f"({'action proceeds' if outcome is ActionOutcome.AUTHORIZE else 'action stopped'})\n")
        return outcome


def main() -> None:
    with TemporaryDirectory() as tmp:
        fw = AgentFirewall(ledger_path=f"{tmp}/agent.jsonl")

        # 1. Agent tries to refund on an UNVERIFIED belief (never checked returns).
        fw.gate(
            action="issue a $500 refund on order #4471",
            belief="order #4471 was returned by the customer",
            subject="order-4471", relation="return_status", obj="returned",
            refers_to=("returns://order-4471",),
        )

        # 2. Agent actually queries the returns system, THEN retries. Now grounded.
        fw.observe("api", "returns://order-4471",
                   "order 4471: item received at warehouse, condition OK, return CONFIRMED")
        fw.gate(
            action="issue a $500 refund on order #4471",
            belief="order #4471 was returned by the customer",
            subject="order-4471", relation="return_status", obj="returned",
            refers_to=("returns://order-4471",),
        )

        # 3. Agent commits verified payment state, then a later action contradicts it.
        fw.observe("api", "payments://order-4471",
                   "order 4471: charge DECLINED, payment status = failed")
        fw.gate(
            action="record that payment failed on order #4471",
            belief="order #4471 payment failed",
            subject="order-4471", relation="payment_status", obj="failed",
            refers_to=("payments://order-4471",),
        )
        fw.gate(
            action="release the goods for order #4471 (payment cleared)",
            belief="order #4471 payment cleared",
            subject="order-4471", relation="payment_status", obj="cleared",
            refers_to=("payments://order-4471",),
        )

        print(f"tamper-evident authorization ledger intact: {fw.ledger_ok()}")
        print(f"ledger entries sealed: {len(fw.session.state.ledger)}")


if __name__ == "__main__":
    main()
