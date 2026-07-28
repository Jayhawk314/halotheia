# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""A tiny tools module to demonstrate `--wrap` auto-recording.

Point the honesty server at it:
    python -m halotheia.honesty_server --wrap examples.sample_tools

Now `read_file` and `fetch` are served as auto-recording tools: when the model
calls them, the wrapper records what was actually touched, so a later claim
about that file/url grounds by construction — and a claim about something never
fetched stays hollow.
"""

from __future__ import annotations

from pathlib import Path


def read_file(path: str) -> str:
    """Read a text file (records access to file://<path>)."""
    return Path(path).read_text(encoding="utf-8")


def fetch(url: str) -> str:
    """Stub fetch (records access to url://<url>); no real network here."""
    return f"(stub) retrieved {url}"


TOOLS = [read_file, fetch]
