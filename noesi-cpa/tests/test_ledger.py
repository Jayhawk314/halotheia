# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""Tests for the verdict-ledger UI generator.

Collection always includes the Apollo reconstruction (no corpus needed); corpus
engagements are additive. Rendering must embed parseable JSON and a document
shell only when not embedded.
"""

from __future__ import annotations

import json
import re

from noesis.audit.ledger import collect, render


def test_collect_includes_apollo_and_summarizes() -> None:
    d = collect()
    names = [e["name"] for e in d["engagements"]]
    assert "Apollo Shoes (reconstructed)" in names
    assert d["summary"]["total"] == len(d["rows"]) > 0
    assert d["summary"]["refusals"] == len(d["refusals"]) >= 1
    # every row is a sealed receipt with a 64-char hash
    assert all(len(r["receipt"]) == 64 for r in d["rows"])
    # counts add up
    assert sum(d["summary"]["by_verdict"].values()) == d["summary"]["total"]


def test_render_embeds_parseable_json() -> None:
    d = collect()
    html = render(d)
    assert html.lstrip().startswith("<!doctype html>")
    m = re.search(r'<script id="ledger-data" type="application/json">(.*?)</script>', html, re.S)
    assert m, "embedded data script missing"
    payload = m.group(1).replace("\\u003c", "<")
    assert json.loads(payload)["summary"]["total"] == d["summary"]["total"]
    assert "</script>" not in m.group(1)         # no embed-breaking sequence
    assert "prefers-color-scheme" in html and 'data-theme' in html  # both themes styled


def test_render_embedded_omits_shell() -> None:
    frag = render(collect(), embedded=True)
    assert "<!doctype" not in frag.lower()
    assert "<style>" in frag and 'id="ledger-data"' in frag


def test_collect_ingests_a_client_gl_file() -> None:
    from pathlib import Path
    d = collect(gl_files=[str(Path(__file__).parent / "fixtures" / "gl_messy.csv")])
    assert any(e["name"].startswith("Client GL") for e in d["engagements"])
    assert any(r["engagement"].startswith("Client GL") for r in d["rows"])


if __name__ == "__main__":
    import pytest
    raise SystemExit(pytest.main([__file__, "-q"]))
