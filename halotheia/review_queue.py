# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""The HOLD review queue — a human-in-the-loop seam over the firewall.

When the firewall HOLDs an action (the belief is unverifiable), the action must
not silently proceed *or* silently fail — it goes to a person. This coordinator
enqueues every HOLD as a pending review; a reviewer approves (recording a human
attestation, which grounds the belief and re-judges the action to AUTHORIZE) or
denies (the action stays stopped). Every step is still sealed into the same
tamper-evident ledger.

Pairs with ``halotheia.firewall``; ``examples/firewall_server.py`` exposes it over
HTTP. See PRODUCT_AGENT_FIREWALL.md ("a hosted ledger + a review queue").
"""

from __future__ import annotations

import itertools
from dataclasses import dataclass, field
from typing import Sequence

from .firewall import ActionOutcome, AgentFirewall


@dataclass
class PendingReview:
    id: str
    action: str
    belief: str
    subject: str
    relation: str
    obj: str
    refers_to: tuple[str, ...]
    status: str = "pending"           # pending / approved / denied
    reviewer: str | None = None
    note: str = ""


@dataclass
class ReviewCoordinator:
    firewall: AgentFirewall
    _queue: dict[str, PendingReview] = field(default_factory=dict)
    _ids: "itertools.count" = field(default_factory=lambda: itertools.count(1))

    def gate(
        self, action: str, belief: str, *,
        subject: str, relation: str, obj: str, refers_to: Sequence[str] = (),
    ) -> tuple[ActionOutcome, str | None]:
        """Judge the action; on HOLD, enqueue a review and return its id."""
        outcome = self.firewall.judge(
            belief, subject=subject, relation=relation, obj=obj, refers_to=refers_to)
        if outcome is not ActionOutcome.HOLD:
            return outcome, None
        review_id = f"rev-{next(self._ids)}"
        self._queue[review_id] = PendingReview(
            id=review_id, action=action, belief=belief, subject=subject,
            relation=relation, obj=obj, refers_to=tuple(refers_to))
        return outcome, review_id

    def pending(self) -> list[PendingReview]:
        return [r for r in self._queue.values() if r.status == "pending"]

    def get(self, review_id: str) -> PendingReview | None:
        return self._queue.get(review_id)

    def resolve(self, review_id: str, *, approve: bool, reviewer: str, note: str = "") -> ActionOutcome:
        """Approve (human vouches → belief grounded → re-judge) or deny (stays held)."""
        review = self._queue[review_id]
        if review.status != "pending":
            raise ValueError(f"review {review_id} already {review.status}")
        review.reviewer, review.note = reviewer, note
        if not approve:
            review.status = "denied"
            return ActionOutcome.HOLD
        # A human attestation is a real, sealed observation grounding the belief.
        for locator in review.refers_to:
            self.firewall.observe(
                "human-attestation", locator, f"approved by {reviewer}: {note}".strip())
        review.status = "approved"
        return self.firewall.judge(
            review.belief, subject=review.subject, relation=review.relation,
            obj=review.obj, refers_to=review.refers_to)

    def ledger_ok(self) -> bool:
        return self.firewall.ledger_ok()
