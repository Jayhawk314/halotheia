"""The epistemic firewall: gate an agent action on the belief behind it.

Every guardrail on the market checks whether an action is *permitted* (budget
caps, tool-eligibility, permission policy). This gates the action on whether the
belief it rests on is *verified* — grounded in a real observation, and not in
conflict with something already established as true. The judge is deterministic
(never another LLM) and every decision is sealed into a hash-chained,
tamper-evident ledger.

Built directly on the honesty core (``halotheia.honesty``); this module is the
thin action-gating layer over it. See PRODUCT_AGENT_FIREWALL.md.
"""

from __future__ import annotations

from enum import Enum
from typing import Sequence

from .contracts import DecisionState
from .honesty import HonestySession


class ActionOutcome(Enum):
    AUTHORIZE = "AUTHORIZE"   # belief verified — the action may proceed
    HOLD = "HOLD"             # belief unverified — escalate to a human
    BLOCK = "BLOCK"           # belief contradicts known state — refuse


_OUTCOME = {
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

    def judge(
        self,
        belief: str,
        *,
        subject: str,
        relation: str,
        obj: str,
        refers_to: Sequence[str] = (),
        commit_on_authorize: bool = True,
    ) -> ActionOutcome:
        """Judge `belief`; authorize / hold / block, and seal the receipt."""
        decision = self.session.assess(
            belief, subject=subject, relation=relation, obj=obj,
            refers_to=tuple(refers_to), proposer="agent",
        )
        outcome = _OUTCOME[decision.state]
        if outcome is ActionOutcome.AUTHORIZE and commit_on_authorize:
            # The verified belief becomes durable state, so a *later* action that
            # contradicts it is caught as a conflict.
            self.session.commit(decision)
        return outcome

    def ledger_ok(self) -> bool:
        return self.session.ledger_ok()
