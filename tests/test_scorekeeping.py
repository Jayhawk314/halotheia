# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""The honesty track record aggregated from a persisted ledger."""

from __future__ import annotations

from halotheia.honesty import HonestySession
from halotheia.scorekeeping import load_assessments, render_html, score


def _seed(path):
    """A session mixing two proposers, two domains, and all three outcomes."""
    s = HonestySession(ledger_path=path)
    s.record_access("file", "file://a", content="def run(): ...")
    # model-x, code domain: one grounded accept, one hollow quarantine
    s.assess_and_commit("a defines run", subject="a", relation="defines", obj="run",
                        refers_to=["file://a"], proposer="model-x", tags=["code"])
    s.assess("b defines run", refers_to=["file://b"], proposer="model-x", tags=["code"])  # hollow
    # model-y, docs domain: a conflict reject (restates a committed fact differently)
    s.assess("a defines main", subject="a", relation="defines", obj="main",
             refers_to=["file://a"], proposer="model-y", tags=["docs"])  # CONFLICT -> reject


def test_track_record_counts_and_rates(tmp_path):
    path = tmp_path / "s.jsonl"
    _seed(path)
    board = score(load_assessments([path])).view()

    o = board["overall"]
    assert o["assessments"] == 3
    assert (o["accept"], o["quarantine"], o["reject"]) == (1, 1, 1)
    assert o["grounding_rate"] == round(1 / 3, 4)

    # per-proposer track record
    assert board["by_proposer"]["model-x"]["assessments"] == 2
    assert board["by_proposer"]["model-x"]["accept"] == 1
    assert board["by_proposer"]["model-y"]["reject"] == 1

    # per-domain
    assert board["by_tag"]["code"]["assessments"] == 2
    assert board["by_tag"]["docs"]["reject"] == 1

    # why the failures happened
    assert board["failure_modes"].get("HOLLOW") == 1
    assert board["failure_modes"].get("CONFLICT") == 1

    assert board["timespan"]["first"] is not None


def test_reads_multiple_ledgers(tmp_path):
    a, b = tmp_path / "a.jsonl", tmp_path / "b.jsonl"
    HonestySession(ledger_path=a).assess("x", refers_to=["file://x"], proposer="m")  # hollow
    s = HonestySession(ledger_path=b)
    s.record_access("file", "file://y", content="y")
    s.assess("y", subject="y", relation="is", obj="here", refers_to=["file://y"], proposer="m")  # accept
    board = score(load_assessments([a, b])).view()
    assert board["overall"]["assessments"] == 2
    assert board["by_proposer"]["m"]["accept"] == 1
    assert board["by_proposer"]["m"]["quarantine"] == 1


def test_empty_ledger_is_safe(tmp_path):
    board = score(load_assessments([tmp_path / "nope.jsonl"])).view()
    assert board["overall"]["assessments"] == 0
    assert board["overall"]["grounding_rate"] == 0.0


def test_html_dashboard_is_self_contained_and_shows_the_numbers(tmp_path):
    path = tmp_path / "s.jsonl"
    _seed(path)
    doc = render_html(score(load_assessments([path])))
    assert doc.startswith("<!doctype html>")
    # self-contained: no external requests (Artifact CSP + local-open both need this)
    assert "http://" not in doc and "https://" not in doc
    assert "src=" not in doc and "@import" not in doc
    # the headline number and a proposer breakdown are present
    assert "Honesty track record" in doc
    assert "model-x" in doc and "model-y" in doc
    # theme-aware: both media query and data-theme overrides exist
    assert "prefers-color-scheme:dark" in doc and 'data-theme="dark"' in doc


def test_empty_ledger_html_is_safe(tmp_path):
    doc = render_html(score(load_assessments([tmp_path / "nope.jsonl"])))
    assert "No assessments recorded yet" in doc
