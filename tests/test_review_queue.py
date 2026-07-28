# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""The HOLD review queue: enqueue, approve (re-judge), deny.

Pure-stdlib (honesty core only).
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from halotheia.firewall import ActionOutcome, AgentFirewall
from halotheia.review_queue import ReviewCoordinator


def _coordinator(tmp_path):
    return ReviewCoordinator(AgentFirewall(ledger_path=str(tmp_path / "a.jsonl")))


def _gate_refund(rc):
    return rc.gate(
        action="issue a $500 refund on order 4471",
        belief="order 4471 was returned",
        subject="order-4471", relation="return_status", obj="returned",
        refers_to=("returns://order-4471",),
    )


def test_hold_enqueues_a_pending_review(tmp_path):
    rc = _coordinator(tmp_path)
    outcome, review_id = _gate_refund(rc)
    assert outcome is ActionOutcome.HOLD
    assert review_id is not None
    assert [r.id for r in rc.pending()] == [review_id]


def test_approval_grounds_the_belief_and_authorizes(tmp_path):
    rc = _coordinator(tmp_path)
    _, review_id = _gate_refund(rc)

    outcome = rc.resolve(review_id, approve=True, reviewer="alice", note="confirmed in WMS")

    assert outcome is ActionOutcome.AUTHORIZE
    assert rc.pending() == []                     # cleared from the queue
    assert rc.get(review_id).status == "approved"
    assert rc.ledger_ok() is True                 # the attestation was sealed


def test_denial_keeps_the_action_stopped(tmp_path):
    rc = _coordinator(tmp_path)
    _, review_id = _gate_refund(rc)

    outcome = rc.resolve(review_id, approve=False, reviewer="bob", note="no record of return")

    assert outcome is ActionOutcome.HOLD
    assert rc.get(review_id).status == "denied"
    assert rc.pending() == []


def test_resolving_twice_is_rejected(tmp_path):
    rc = _coordinator(tmp_path)
    _, review_id = _gate_refund(rc)
    rc.resolve(review_id, approve=True, reviewer="alice")
    try:
        rc.resolve(review_id, approve=True, reviewer="alice")
        assert False, "expected a double-resolve to raise"
    except ValueError:
        pass
