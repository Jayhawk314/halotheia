# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""The epistemic firewall as a Claude Code hook — plan-native, zero tokens.

This turns the firewall into a layer you switch on inside your own terminal
Claude Code sessions. It makes NO model calls of its own — it is a deterministic
local script that rides on whatever auth Claude Code already uses (your plan). No
API key, no credits.

Two hook events do the work, mirroring the honesty core:

  PostToolUse on Read   -> record that Claude actually opened a file (an observation)
  PreToolUse on Edit    -> DENY if Claude never read the file this session
  PreToolUse on Write   -> DENY if it would overwrite an existing, unread file

State survives across the many separate hook processes of one session via the
tamper-evident ledger, keyed by Claude Code's ``session_id``.

Wire it up (see CLAUDE_CODE_HOOK.md): point a PreToolUse ``Edit|Write`` matcher
and a PostToolUse ``Read`` matcher at ``python <this file>``.
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
from pathlib import Path
from typing import Any


def _repo_root() -> str:
    return str(Path(__file__).resolve().parents[1])


if __package__ in (None, ""):  # run as a bare script by Claude Code
    if _repo_root() not in sys.path:
        sys.path.insert(0, _repo_root())

from halotheia.honesty import HonestySession  # noqa: E402


def _ledger_path(session_id: str, ledger_dir: str | None) -> str:
    base = ledger_dir or os.environ.get("HALOTHEIA_HOOK_LEDGER_DIR") \
        or os.path.join(tempfile.gettempdir(), "halotheia-hooks")
    os.makedirs(base, exist_ok=True)
    safe = "".join(c if c.isalnum() or c in "-_" else "_" for c in session_id or "default")
    return os.path.join(base, f"{safe}.jsonl")


def _norm(path: str) -> str:
    """Canonical form so Read and Edit of the same file match (Windows-safe)."""
    return os.path.normcase(os.path.abspath(path))


def _deny(reason: str) -> dict[str, Any]:
    return {"hookSpecificOutput": {
        "hookEventName": "PreToolUse",
        "permissionDecision": "deny",
        "permissionDecisionReason": reason,
    }}


def run(event: dict[str, Any], *, ledger_dir: str | None = None) -> dict[str, Any]:
    """Process one hook event; return the JSON to print ({} = no opinion).

    Pure enough to test directly: pass a crafted event and a ledger_dir.
    """
    name = event.get("hook_event_name")
    tool = event.get("tool_name", "")
    ti = event.get("tool_input") or {}
    session = HonestySession(ledger_path=_ledger_path(event.get("session_id", ""), ledger_dir))

    if name == "PostToolUse":
        if tool in ("Read", "NotebookRead"):
            fp = ti.get("file_path") or ti.get("notebook_path")
            if fp:
                resp = event.get("tool_response")
                session.record_access("file", _norm(fp),
                                      resp if isinstance(resp, str) else None)
        return {}

    if name == "PreToolUse":
        fp = ti.get("file_path")
        if not fp:
            return {}
        locator = _norm(fp)
        grounded = locator in session.state.access
        if tool == "Edit" and not grounded:
            return _deny(
                f"Firewall: about to Edit {fp}, but it was never read this session. "
                f"Read the file first so the change is grounded in its actual contents.")
        if tool == "Write" and os.path.exists(fp) and not grounded:
            return _deny(
                f"Firewall: about to overwrite existing file {fp} without reading it "
                f"this session. Read it first, or you may be discarding content blindly.")
    return {}


def main() -> None:
    try:
        event = json.load(sys.stdin)
    except (json.JSONDecodeError, ValueError):
        sys.exit(0)  # nothing to judge; stay out of the way
    output = run(event)
    if output:
        print(json.dumps(output))
    sys.exit(0)


if __name__ == "__main__":
    main()
