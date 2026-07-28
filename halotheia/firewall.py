# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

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


class Firewall:
    """The product: one epistemic firewall for AI agents.

    A single gate over an agent's actions. By default it uses the cheap,
    deterministic grounding judge (no model, no tokens — the plan-native path). If
    you configure a ``knowledge_graph`` and mark a belief ``high_stakes``, it
    escalates that one call to the full COG + ZFC/CAT coherence court. Cheap by
    default, expensive only when the stakes justify it.

        fw = Firewall(ledger_path="audit.jsonl")
        fw.observe("api", "returns://o1", "return CONFIRMED")     # what the agent checked
        fw.check("refund o1", "o1 was returned",                 # the action + its belief
                 subject="o1", relation="return_status", obj="returned",
                 refers_to=["returns://o1"])                     # -> AUTHORIZE / HOLD / BLOCK
    """

    def __init__(self, *, ledger_path: str | None = None, knowledge_graph=None) -> None:
        self.grounding = AgentFirewall(ledger_path)
        self._graph = knowledge_graph
        self._coherence = None  # built lazily so the cheap path stays dependency-free

    @property
    def coherence(self):
        if self._coherence is None:
            if self._graph is None:
                raise RuntimeError("configure knowledge_graph to use coherence checks")
            from .coherence_firewall import CoherenceFirewall
            self._coherence = CoherenceFirewall(self._graph)
        return self._coherence

    def observe(self, kind: str, locator: str, content: str) -> None:
        self.grounding.observe(kind, locator, content)

    def check(
        self, action: str, belief: str, *,
        subject: str, relation: str, obj: str,
        refers_to: Sequence[str] = (), high_stakes: bool = False,
    ) -> ActionOutcome:
        """Gate `action`. Grounding by default; the coherence court when
        ``high_stakes`` and a knowledge graph is configured."""
        if high_stakes and self._graph is not None:
            return self.coherence.judge(subject, relation, obj)
        return self.grounding.judge(
            belief, subject=subject, relation=relation, obj=obj, refers_to=refers_to)

    def ledger_ok(self) -> bool:
        return self.grounding.ledger_ok()
