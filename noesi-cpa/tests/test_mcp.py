# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""Tests for the MCP tool functions (the agent-facing audit operations).

These exercise the pure logic — no MCP SDK and no network. ``screen_company`` hits
live EDGAR, so only its offline error-handling shape is checked here.
"""

from __future__ import annotations

from noesis.mcp import tools


def test_list_engagements_includes_apollo_and_statuses() -> None:
    e = tools.list_engagements()
    assert any(x["name"].startswith("Apollo") for x in e["engagements"])
    assert "unadjusted" in e["dispositions"] and "cleared" in e["dispositions"]
    assert all("findings" in x for x in e["engagements"])


def test_run_engagement_returns_summary_sad_findings_refusals() -> None:
    r = tools.run_engagement(materiality=0)
    assert r["summary"]["total"] > 0
    assert "conclusion" in r["sad"] and "total_unadjusted" in r["sad"]
    assert isinstance(r["refusals"], list) and r["refusals"]
    assert all("finding_id" in f and len(f["receipt"]) == 16 for f in r["findings"])


def test_list_findings_filters_by_verdict() -> None:
    everything = tools.list_findings()
    clash = tools.list_findings(verdict="CLASH")
    assert clash["count"] <= everything["count"]
    assert all(f["verdict"] == "CLASH" for f in clash["findings"])


def test_get_finding_detail_and_not_found() -> None:
    fid = tools.list_findings(verdict="CLASH")["findings"][0]["finding_id"]
    det = tools.get_finding(fid)
    assert det["finding_id"] == fid and len(det["receipt"]) == 64 and "evidence" in det
    assert "error" in tools.get_finding("does|not|exist")


def test_dispose_flows_into_the_sad(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(tools, "_DISPO", tmp_path / "dispositions.json")
    run = tools.run_engagement(materiality=250000)
    target = next(f for f in run["findings"] if f["verdict"] == "CLASH" and isinstance(f["score"], (int, float)))
    assert tools.dispose_finding(target["finding_id"], "unadjusted", "client declines")["ok"]
    sad = tools.summary_of_audit_differences(250000)
    assert sad["total_unadjusted"] > 0 and len(sad["unadjusted"]) >= 1
    # invalid status is rejected cleanly, not raised
    bad = tools.dispose_finding(target["finding_id"], "bogus")
    assert bad["ok"] is False and "valid_statuses" in bad


def test_audit_gl_file_tool_ingests_client_books() -> None:
    r = tools.audit_gl_file("tests/fixtures/gl_messy.csv", "2023-12-31")
    assert r["engagement"].startswith("Client GL") and r["foots"] is False
    assert any(f["policy"] == "gl.foots_v1" for f in r["findings"])
    assert all(len(f["finding_id"].split("|")) == 3 for f in r["findings"])


def test_dispose_records_to_tamper_evident_trail(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(tools, "_DISPO", tmp_path / "d.json")
    monkeypatch.setattr(tools, "_TRAIL", tmp_path / "trail.jsonl")
    run = tools.run_engagement(materiality=250000)
    target = next(f for f in run["findings"] if f["verdict"] == "CLASH")
    assert tools.dispose_finding(target["finding_id"], "unadjusted")["ok"]
    v = tools.verify_trail()
    assert v["ok"] and v["entries"] == 1
    assert v["events"][0]["actor"] == "agent" and v["events"][0]["status"] == "unadjusted"


def test_screen_company_returns_clean_error_on_bad_ticker() -> None:
    out = tools.screen_company("____nope____", 2022)
    assert "error" in out and out["ticker"] == "____nope____"


if __name__ == "__main__":
    import pytest
    raise SystemExit(pytest.main([__file__, "-q"]))
