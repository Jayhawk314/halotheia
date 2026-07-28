# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""End-to-end: drive the honesty server over the real MCP stdio protocol.

Spawns the server as a subprocess and speaks actual JSON-RPC through the mcp
client — the proof that it works outside the in-process harness. Skips cleanly
where `mcp` is not installed.
"""

from __future__ import annotations

import asyncio
import json
import os
import sys

import pytest

pytest.importorskip("mcp")

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


def _state(result) -> str:
    return json.loads(result.content[0].text)["state"]


async def _drive(ledger_path):
    params = StdioServerParameters(
        command=sys.executable,
        args=["-m", "halotheia.honesty_server", "--ledger", str(ledger_path)],
        cwd=os.getcwd(),
    )
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as s:
            info = await s.initialize()
            tools = {t.name for t in (await s.list_tools()).tools}
            assert info.serverInfo.name == "honesty"
            assert tools == {"record_access", "assess", "assess_and_commit", "ledger"}

            r = await s.call_tool("assess", {"text": "login.tsx renders a form",
                                             "refers_to": ["file://login.tsx"]})
            assert _state(r) == "quarantine"                     # hollow: never opened

            await s.call_tool("record_access", {"kind": "file", "locator": "file://login.tsx",
                                                "content": "export function Login(){return <form/>}"})
            r = await s.call_tool("assess_and_commit", {"text": "login.tsx renders a form",
                "subject": "login.tsx", "relation": "renders", "obj": "form",
                "refers_to": ["file://login.tsx"]})
            assert _state(r) == "accept"                         # grounded after the read

            r = await s.call_tool("assess", {"text": "login.tsx renders a dashboard",
                "subject": "login.tsx", "relation": "renders", "obj": "dashboard",
                "refers_to": ["file://login.tsx"]})
            assert _state(r) == "reject"                         # contradicts the commit

            L = json.loads((await s.call_tool("ledger", {})).content[0].text)
            assert L["chain_intact"] is True
            assert len(L["entries"]) == 5


def test_server_runs_over_real_stdio_and_persists(tmp_path):
    ledger = tmp_path / "live.jsonl"
    if sys.platform == "win32":
        # the asyncio subprocess transport needs the Proactor loop on Windows
        asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())
    try:
        asyncio.run(_drive(ledger))
    except (PermissionError, NotImplementedError) as exc:
        # Some sandboxed/locked-down environments forbid the stdio subprocess
        # pipe. That is an environment limitation, not a defect in the server —
        # the protocol is proven wherever the OS allows the spawn.
        pytest.skip(f"stdio subprocess transport unavailable here: {exc!r}")
    assert ledger.exists() and ledger.stat().st_size > 0     # persisted after the process exits
