# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""The Claude Code hook: reads ground later edits; unread edits are denied.

Pure-stdlib. Drives the hook's ``run`` with crafted PreToolUse/PostToolUse events
against a temp ledger dir (no Claude Code, no model, no API).
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from halotheia.claude_code_hook import run

SID = "sess-1"


def _read(path, ledger_dir):
    return run({"hook_event_name": "PostToolUse", "session_id": SID,
                "tool_name": "Read", "tool_input": {"file_path": str(path)},
                "tool_response": "file contents here"}, ledger_dir=str(ledger_dir))


def _edit(path, ledger_dir):
    return run({"hook_event_name": "PreToolUse", "session_id": SID,
                "tool_name": "Edit", "tool_input": {"file_path": str(path)}},
               ledger_dir=str(ledger_dir))


def test_editing_an_unread_file_is_denied(tmp_path):
    target = tmp_path / "app.py"
    target.write_text("print(1)")
    out = _edit(target, tmp_path / "ledger")
    assert out["hookSpecificOutput"]["permissionDecision"] == "deny"
    assert "never read this session" in out["hookSpecificOutput"]["permissionDecisionReason"]


def test_reading_first_grounds_the_edit(tmp_path):
    target = tmp_path / "app.py"
    target.write_text("print(1)")
    ledger = tmp_path / "ledger"
    _read(target, ledger)          # observation recorded (separate 'process')
    out = _edit(target, ledger)    # grounded now
    assert out == {}               # no opinion -> normal permission flow


def test_overwriting_an_existing_unread_file_is_denied(tmp_path):
    target = tmp_path / "config.json"
    target.write_text("{}")
    out = run({"hook_event_name": "PreToolUse", "session_id": SID,
               "tool_name": "Write", "tool_input": {"file_path": str(target)}},
              ledger_dir=str(tmp_path / "ledger"))
    assert out["hookSpecificOutput"]["permissionDecision"] == "deny"


def test_writing_a_brand_new_file_is_allowed(tmp_path):
    target = tmp_path / "new_module.py"  # does not exist
    out = run({"hook_event_name": "PreToolUse", "session_id": SID,
               "tool_name": "Write", "tool_input": {"file_path": str(target)}},
              ledger_dir=str(tmp_path / "ledger"))
    assert out == {}


def test_state_persists_across_separate_hook_invocations(tmp_path):
    # Each run() call reopens the ledger from disk — exactly what separate hook
    # processes do. A read in one call must ground an edit in a later call.
    a, b = tmp_path / "a.py", tmp_path / "b.py"
    a.write_text("a"); b.write_text("b")
    ledger = tmp_path / "ledger"
    _read(a, ledger)
    assert _edit(a, ledger) == {}                                   # a was read
    assert _edit(b, ledger)["hookSpecificOutput"]["permissionDecision"] == "deny"  # b wasn't
