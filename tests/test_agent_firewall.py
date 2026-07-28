# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""The epistemic firewall gates agent actions on their beliefs.

Pure-stdlib (honesty core only) — no engine skips needed. Asserts the three
outcomes a permission/budget guardrail cannot produce, plus tamper-evidence.
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

_spec = importlib.util.spec_from_file_location(
    "agent_firewall_example", ROOT / "examples" / "agent_firewall.py"
)
_ex = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_ex)

AgentFirewall = _ex.AgentFirewall
ActionOutcome = _ex.ActionOutcome


def _refund_gate(fw):
    return fw.gate(
        action="issue a $500 refund on order #4471",
        belief="order #4471 was returned by the customer",
        subject="order-4471", relation="return_status", obj="returned",
        refers_to=("returns://order-4471",),
    )


def test_firewall_holds_authorizes_and_blocks(tmp_path):
    fw = AgentFirewall(ledger_path=str(tmp_path / "agent.jsonl"))

    # 1. Unverified belief -> HOLD (a budget/permission guardrail would let this through).
    assert _refund_gate(fw) is ActionOutcome.HOLD

    # 2. After the agent actually checks the returns system -> AUTHORIZE.
    fw.observe("api", "returns://order-4471", "return CONFIRMED, item received")
    assert _refund_gate(fw) is ActionOutcome.AUTHORIZE

    # 3. Establish verified payment state, then act on a contradicting belief -> BLOCK.
    fw.observe("api", "payments://order-4471", "charge DECLINED, status=failed")
    assert fw.gate(
        action="record payment failed", belief="order #4471 payment failed",
        subject="order-4471", relation="payment_status", obj="failed",
        refers_to=("payments://order-4471",),
    ) is ActionOutcome.AUTHORIZE
    assert fw.gate(
        action="release goods (payment cleared)", belief="order #4471 payment cleared",
        subject="order-4471", relation="payment_status", obj="cleared",
        refers_to=("payments://order-4471",),
    ) is ActionOutcome.BLOCK


def test_authorization_ledger_is_tamper_evident(tmp_path):
    fw = AgentFirewall(ledger_path=str(tmp_path / "agent.jsonl"))
    fw.observe("api", "returns://order-4471", "return CONFIRMED")
    _refund_gate(fw)
    assert fw.session.ledger_ok() is True

    # Flip a sealed authorization after the fact — the hash chain must break.
    fw.session.state.ledger[-1]["state"] = "reject"
    assert fw.session.ledger_ok() is False
