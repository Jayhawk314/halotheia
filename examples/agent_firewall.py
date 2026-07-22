"""The epistemic firewall for autonomous agents.

Every guardrail on the market today answers one question: *is this action
permitted?* — budget caps, tool-eligibility, permission policy. None of them
check the **belief the action rests on**. A budget cap will happily let an agent
that is *allowed* to issue refunds issue one for a return that never happened.

This firewall gates the **action on its belief**. Before an agent acts, the
belief behind the action must clear the court:

  * grounded in a real access/execution receipt        -> AUTHORIZE the action
  * asserted but never actually verified (HOLLOW)       -> HOLD for a human
  * contradicts something already established as true    -> BLOCK the action

The judge is deterministic (never another LLM), and every decision is sealed into
a hash-chained, tamper-evident ledger — the record you need the day an agent's
action is disputed. It is built directly on the honesty core (`halotheia.honesty`);
this file is only the thin action-gating layer over it.

Run it:

    python -m examples.agent_firewall
"""

from __future__ import annotations

import sys
from enum import Enum
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from halotheia.contracts import DecisionState
from halotheia.honesty import HonestySession


class ActionOutcome(Enum):
    AUTHORIZE = "AUTHORIZE"   # belief verified — the action may proceed
    HOLD = "HOLD"             # belief unverified — escalate to a human
    BLOCK = "BLOCK"           # belief contradicts known state — refuse


_MAP = {
    DecisionState.ACCEPT: ActionOutcome.AUTHORIZE,
    DecisionState.QUARANTINE: ActionOutcome.HOLD,
    DecisionState.REJECT: ActionOutcome.BLOCK,
}


class AgentFirewall:
    """Wraps a HonestySession so an *action* is gated on its *belief*."""

    def __init__(self, ledger_path: str | None = None) -> None:
        self.session = HonestySession(ledger_path=ledger_path)

    def observe(self, kind: str, locator: str, content: str) -> None:
        """The agent actually checked something — record the execution receipt."""
        self.session.record_access(kind, locator, content)

    def gate(
        self, action: str, belief: str, *,
        subject: str, relation: str, obj: str,
        refers_to=(), commit_on_authorize: bool = True,
    ) -> ActionOutcome:
        """Judge the belief behind `action`; authorize / hold / block accordingly."""
        decision = self.session.assess(
            belief, subject=subject, relation=relation, obj=obj,
            refers_to=refers_to, proposer="ops-agent",
        )
        outcome = _MAP[decision.state]
        if outcome is ActionOutcome.AUTHORIZE and commit_on_authorize:
            # The verified belief becomes durable state, so a *later* action that
            # contradicts it is caught as a conflict.
            self.session.commit(decision)
        verdicts = {r.capability.value: r.native_verdict for r in decision.receipts}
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

        print(f"tamper-evident authorization ledger intact: {fw.session.ledger_ok()}")
        print(f"ledger entries sealed: {len(fw.session.state.ledger)}")


if __name__ == "__main__":
    main()
