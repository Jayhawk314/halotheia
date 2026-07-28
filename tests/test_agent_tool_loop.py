# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""Proof-carrying tool calls: the firewall gates real tool dispatch.

Pure-stdlib (honesty core only). Drives the adapter with simulated Anthropic
tool_use blocks — no live API — asserting an unverified write is refused as an
error tool_result and never executes, and a verified one runs.
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

_spec = importlib.util.spec_from_file_location(
    "agent_tool_loop_example", ROOT / "examples" / "agent_tool_loop.py"
)
_ex = importlib.util.module_from_spec(_spec)
# Register before exec: @dataclass under `from __future__ import annotations`
# resolves cls.__module__ via sys.modules during class creation.
sys.modules[_spec.name] = _ex
_spec.loader.exec_module(_ex)

from halotheia.firewall import AgentFirewall  # noqa: E402


def _call():
    return _ex._FakeToolUse("toolu_1", "issue_refund", {"order_id": "4471", "amount": 500})


def test_unverified_write_is_refused_and_does_not_execute(tmp_path):
    fw = AgentFirewall(ledger_path=str(tmp_path / "a.jsonl"))
    tools = _ex.build_ops_tools(fw)

    result = tools.dispatch(_call())

    assert result["type"] == "tool_result"
    assert result.get("is_error") is True
    assert "HOLD" in result["content"]
    # The real refund text is never produced — the side effect did not happen.
    assert "refund of $500 issued" not in result["content"]


def test_verified_write_executes(tmp_path):
    fw = AgentFirewall(ledger_path=str(tmp_path / "a.jsonl"))
    tools = _ex.build_ops_tools(fw)

    tools.observe("api", "returns://order-4471", "return CONFIRMED")
    result = tools.dispatch(_call())

    assert result.get("is_error") is None
    assert "refund of $500 issued on order 4471" in result["content"]


def test_openai_style_tool_call_is_gated_the_same_way(tmp_path):
    fw = AgentFirewall(ledger_path=str(tmp_path / "a.jsonl"))
    tools = _ex.build_ops_tools(fw)

    # An OpenAI-/LangChain-shaped call (arguments as a JSON string).
    openai_call = {
        "id": "call_1",
        "type": "function",
        "function": {"name": "issue_refund",
                     "arguments": '{"order_id": "4471", "amount": 500}'},
    }
    normalized = _ex.normalize_openai(openai_call)

    # Same firewall verdict as the Anthropic-shaped path: HOLD before verifying...
    unverified = tools.dispatch(normalized)
    assert unverified.get("is_error") is True and "HOLD" in unverified["content"]
    # ...AUTHORIZE after.
    tools.observe("api", "returns://order-4471", "return CONFIRMED")
    assert "refund of $500 issued" in tools.dispatch(normalized)["content"]


def test_belief_conflicting_with_known_state_is_blocked(tmp_path):
    fw = AgentFirewall(ledger_path=str(tmp_path / "a.jsonl"))
    tools = _ex.build_ops_tools(fw)

    # Establish, from a real observation, that the order was NOT returned.
    fw.observe("api", "returns://order-4471", "no return on record")
    fw.judge(
        "order 4471 was not returned", subject="order-4471",
        relation="return_status", obj="not_returned",
        refers_to=("returns://order-4471",),
    )
    # The agent now asserts the opposite to justify a refund.
    result = tools.dispatch(_call())
    assert result.get("is_error") is True
    assert "BLOCK" in result["content"]
