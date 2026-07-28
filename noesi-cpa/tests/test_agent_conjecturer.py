# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""Agent-organ parsing: CLI envelope -> proposals, without spawning the CLI."""

from __future__ import annotations

import json

from noesis.plugins.agent_conjecturer import AgentConjecturer


def _envelope(result: str, is_error: bool = False) -> str:
    return json.dumps({"type": "result", "is_error": is_error, "result": result})


def test_parse_clean_json():
    plugin = AgentConjecturer()
    raw = _envelope('{"proposals": [{"source": "a", "target": "b", "relation": "is_a", '
                    '"confidence": 0.5, "rationale": "r", "evidence": [["a", "x", "is_a"]]}]}')
    proposals = plugin._parse(raw)
    assert proposals is not None and len(proposals) == 1
    assert proposals[0]["source"] == "a"


def test_parse_tolerates_prose_and_fences():
    plugin = AgentConjecturer()
    text = 'Here you go:\n```json\n{"proposals": []}\n```\nDone.'
    assert plugin._parse(_envelope(text)) == []


def test_parse_rejects_cli_error_and_garbage():
    plugin = AgentConjecturer()
    assert plugin._parse(_envelope("Credit balance is too low", is_error=True)) is None
    assert plugin._parse("not json at all") is None
    assert plugin._parse(_envelope("no braces here")) is None


def test_parse_takes_last_line_of_noisy_stdout():
    plugin = AgentConjecturer()
    noisy = "some warning line\n" + _envelope('{"proposals": []}')
    assert plugin._parse(noisy) == []
