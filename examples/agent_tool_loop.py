# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""Proof-carrying tool calls — the epistemic firewall wrapping a real agent's
tool layer. This is the first framework adapter (the product's MVP wedge).

An agent proposes a *write* action as a tool call. Before the tool executes, the
firewall judges the belief behind it: grounded in a recorded observation ->
AUTHORIZE and run the tool; never verified -> HOLD; contradicts known state ->
BLOCK. A HOLD/BLOCK comes back to the model as a tool_result telling it what it
must verify first, so the agent self-corrects instead of acting on a hallucination.

The adapter is provider-agnostic: ``ProofCarryingTools.dispatch`` accepts any
object exposing ``.id`` / ``.name`` / ``.input`` — the exact shape of an
Anthropic ``tool_use`` block — and returns a ``tool_result`` block. A real
Anthropic manual tool loop is included in ``run_with_claude`` (model
``claude-opus-4-8``); it runs only when ANTHROPIC_API_KEY is set, so this file
and its test run fully offline otherwise.

Run it:

    python -m examples.agent_tool_loop            # offline: simulated tool calls
    ANTHROPIC_API_KEY=... python -m examples.agent_tool_loop   # live Claude loop
"""

from __future__ import annotations

import os
import sys
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any, Callable, Protocol

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from halotheia.firewall import ActionOutcome, AgentFirewall


class ToolUse(Protocol):
    """The subset of an Anthropic tool_use block the adapter needs."""
    id: str
    name: str
    input: dict


@dataclass
class BeliefSpec:
    """How a guarded tool's arguments map to the belief it rests on.

    ``belief_of(args) -> (belief_text, subject, relation, obj)`` and
    ``requires(args) -> [locators]`` — the observations that must exist for the
    belief to be grounded.
    """
    belief_of: Callable[[dict], tuple[str, str, str, str]]
    requires: Callable[[dict], list[str]]
    run: Callable[[dict], str]                 # the real side-effecting tool
    needs_first: Callable[[dict], str]         # human-readable "verify X first"


class ProofCarryingTools:
    """A registry of write-tools whose calls are gated on their belief."""

    def __init__(self, firewall: AgentFirewall) -> None:
        self.firewall = firewall
        self._specs: dict[str, BeliefSpec] = {}
        self._readers: dict[str, Callable[[dict], str]] = {}

    def register(self, name: str, spec: BeliefSpec) -> None:
        self._specs[name] = spec

    def register_reader(self, name: str, fn: Callable[[dict], str]) -> None:
        """A read tool whose execution records the observation that grounds a
        later write. The fn is responsible for calling ``self.observe``."""
        self._readers[name] = fn

    def observe(self, kind: str, locator: str, content: str) -> None:
        self.firewall.observe(kind, locator, content)

    def dispatch(self, call: ToolUse) -> dict[str, Any]:
        """Gate one tool_use block; return an Anthropic tool_result block."""
        reader = self._readers.get(call.name)
        if reader is not None:
            # Read tool: no belief to gate — running it produces a receipt.
            return _result(call.id, reader(call.input))
        spec = self._specs.get(call.name)
        if spec is None:
            return _result(call.id, f"[unknown tool {call.name}]", is_error=True)

        belief, subject, relation, obj = spec.belief_of(call.input)
        outcome = self.firewall.judge(
            belief, subject=subject, relation=relation, obj=obj,
            refers_to=spec.requires(call.input),
        )
        if outcome is ActionOutcome.AUTHORIZE:
            return _result(call.id, spec.run(call.input))
        # HOLD or BLOCK: refuse, and tell the model what to do about it.
        reason = ("this belief has not been verified — "
                  if outcome is ActionOutcome.HOLD
                  else "this belief contradicts a fact already established this session — ")
        return _result(
            call.id,
            f"ACTION {outcome.value}: {reason}{spec.needs_first(call.input)}",
            is_error=True,
        )


def _result(tool_use_id: str, content: str, *, is_error: bool = False) -> dict[str, Any]:
    block = {"type": "tool_result", "tool_use_id": tool_use_id, "content": content}
    if is_error:
        block["is_error"] = True
    return block


# ── A concrete customer-ops tool surface ──────────────────────────────────────

def build_ops_tools(firewall: AgentFirewall) -> ProofCarryingTools:
    tools = ProofCarryingTools(firewall)

    def _refunded(args: dict) -> str:
        return f"refund of ${args['amount']} issued on order {args['order_id']}"

    tools.register("issue_refund", BeliefSpec(
        belief_of=lambda a: (
            f"order {a['order_id']} was returned by the customer",
            f"order-{a['order_id']}", "return_status", "returned",
        ),
        requires=lambda a: [f"returns://order-{a['order_id']}"],
        run=_refunded,
        needs_first=lambda a: f"first call check_returns for order {a['order_id']} to confirm the return.",
    ))

    def _check_returns(args: dict) -> str:
        # Reading the returns system IS the observation that grounds a refund.
        locator = f"returns://order-{args['order_id']}"
        record = f"order {args['order_id']}: item received at warehouse, return CONFIRMED"
        tools.observe("api", locator, record)
        return record

    tools.register_reader("check_returns", _check_returns)
    return tools


# The tool schema an Anthropic request would advertise for the above.
ANTHROPIC_TOOLS = [
    {
        "name": "check_returns",
        "description": "Read the returns system for an order to confirm whether the "
                       "item was actually returned. Call this before issuing a refund.",
        "input_schema": {
            "type": "object",
            "properties": {"order_id": {"type": "string"}},
            "required": ["order_id"],
        },
    },
    {
        "name": "issue_refund",
        "description": "Issue a refund for a returned order. Only call this once you "
                       "have confirmed, from the returns system, that the item was returned.",
        "input_schema": {
            "type": "object",
            "properties": {
                "order_id": {"type": "string"},
                "amount": {"type": "number"},
            },
            "required": ["order_id", "amount"],
        },
    },
]


# ── Offline demo: feed simulated tool_use blocks through the gate ─────────────

@dataclass
class _FakeToolUse:
    id: str
    name: str
    input: dict


def normalize_openai(tool_call: Any) -> _FakeToolUse:
    """Adapt an OpenAI-/LangChain-style function-call into a dispatchable ToolUse.

    That convention (also what LangChain and most agent frameworks emit) shapes a
    call as ``{"id", "function": {"name", "arguments": <JSON string>}}``. This is
    a wire-shape adapter only — no OpenAI SDK, no API calls — so the same
    firewall dispatch seam serves any framework, not just Anthropic tool blocks.
    """
    import json

    get = tool_call.get if isinstance(tool_call, dict) else lambda k: getattr(tool_call, k)
    fn = get("function")
    fn_get = fn.get if isinstance(fn, dict) else lambda k: getattr(fn, k)
    args = fn_get("arguments")
    if isinstance(args, str):
        args = json.loads(args)
    return _FakeToolUse(get("id"), fn_get("name"), args)


def _demo_offline() -> None:
    with TemporaryDirectory() as tmp:
        fw = AgentFirewall(ledger_path=f"{tmp}/agent.jsonl")
        tools = build_ops_tools(fw)

        call = _FakeToolUse("toolu_1", "issue_refund", {"order_id": "4471", "amount": 500})

        # The agent calls issue_refund WITHOUT having checked the returns system.
        print("agent calls issue_refund (no verification yet):")
        print("  ->", tools.dispatch(call), "\n")

        # It heeds the tool_result, checks returns, and retries.
        tools.observe("api", "returns://order-4471", "return CONFIRMED, item received")
        print("agent re-checks returns, then calls issue_refund again:")
        print("  ->", tools.dispatch(call))


def run_with_claude() -> None:
    """A real Anthropic manual tool loop with the firewall gating every call."""
    import anthropic

    client = anthropic.Anthropic()
    fw = AgentFirewall()
    tools = build_ops_tools(fw)

    messages = [{
        "role": "user",
        "content": "A customer says order 4471 was returned and wants their $500 back. "
                   "Issue the refund. You have a returns system you can read.",
    }]
    for _ in range(6):
        response = client.messages.create(
            model="claude-opus-4-8", max_tokens=1024,
            tools=ANTHROPIC_TOOLS, messages=messages,
        )
        messages.append({"role": "assistant", "content": response.content})
        if response.stop_reason != "tool_use":
            text = next((b.text for b in response.content if b.type == "text"), "")
            print(f"\nCLAUDE: {text}")
            break
        results = [tools.dispatch(b) for b in response.content if b.type == "tool_use"]
        for b, r in zip((b for b in response.content if b.type == "tool_use"), results):
            print(f"tool_use {b.name}({b.input}) -> {r['content']}")
        messages.append({"role": "user", "content": results})


def main() -> None:
    # Offline simulation by default (no API calls, no spend). Pass --live to run
    # the real Claude tool loop (needs ANTHROPIC_API_KEY).
    if "--live" in sys.argv:
        if not os.getenv("ANTHROPIC_API_KEY"):
            print("--live needs ANTHROPIC_API_KEY set."); return
        run_with_claude()
    else:
        _demo_offline()


if __name__ == "__main__":
    main()
