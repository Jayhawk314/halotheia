# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""Phase 2: the process-organized engagement view over a UnifiedReport."""

from pathlib import Path

import pytest

from noesis.audit.engagement_view import render_engagement
from noesis.audit.unified import unify
from noesis.seam.verdict import SeamVerdict


def _report():
    exc = SeamVerdict(
        domain="apollo_audit", key=("payables", "AP-1"), verdict="CLASH",
        policy="audit.payables", sources=("recorded", "audit_evidence"),
        score=1200.0, reason="unrecorded liability <script>x</script>",
        evidence={"kind": "exception", "account": "2000"},
    )
    risk = SeamVerdict(
        domain="apollo_audit", key=("journal_entries", "JE-9"), verdict="TENSION",
        policy="audit.journal_entries", sources=("recorded", "audit_evidence"),
        score=50.0, reason="round-dollar weekend entry", evidence={"kind": "risk"},
    )
    return unify([exc, risk], [{"procedure": "payment_to_gl_coherence",
                                "reason": "no GL file", "cycle": "payables"}],
                 "Acme", "2023-12-31").to_dict()


def _ranking():
    return {
        "stats": {"entities": 2, "aggregate_exposure": 6500.0, "materiality": None,
                  "individually_material": None, "immaterial_in_isolation_aggregate": None},
        "ranked": [
            {"entity": "vendor:BIG", "n_findings": 2, "exposure": 6000.0,
             "belief": 0.70, "belief_source": "dempster_shafer", "risk_score": 4200.0,
             "verdicts": ["ORPHAN", "ORPHAN"], "cleared_count": 3,
             "receipt_ids": ["a" * 64], "exposure_algebra": "komposos_additive_quantale",
             "individually_material": None},
            {"entity": "vendor:LONE", "n_findings": 1, "exposure": 500.0,
             "belief": 0.765, "belief_source": "single_detector_proxy", "risk_score": 382.5,
             "verdicts": ["ORPHAN"], "cleared_count": 0, "receipt_ids": ["b" * 64],
             "exposure_algebra": "komposos_additive_quantale", "individually_material": None},
        ],
        "refusals": [],
    }


def test_research_ranking_panel_renders_when_present():
    report = _report()
    report["research_ranking"] = _ranking()
    html = render_engagement(report, operable=True, dispositions={})
    assert 'id="ranktable"' in html
    assert "believed dollars at risk" in html
    assert html.count('data-exp=') == 2          # one row per ranked vendor
    assert "·proxy" in html                        # single-detector belief labelled
    # No panel when the report carries no ranking (e.g. the cycle audit).
    assert 'id="ranktable"' not in render_engagement(_report())


def test_render_is_self_contained_and_process_organized():
    html = render_engagement(_report())
    assert html.lstrip().startswith("<!doctype html>")
    # Phases render as sections, in process order (substantive before scope panel).
    assert "Substantive testing" in html
    assert "Risk assessment" in html
    assert "Refused / Not Concluded" in html
    # Cycle grouping shows humanized cycle names.
    assert "journal entries" in html
    # Sealed receipts are present (64-hex somewhere) and the refusal is shown.
    assert "no GL file" in html
    # No external resources: everything inline.
    assert "http://" not in html and "https://" not in html


def test_reason_html_is_escaped():
    html = render_engagement(_report())
    assert "<script>x</script>" not in html
    assert "&lt;script&gt;" in html


def test_embedded_fragment_omits_doctype():
    frag = render_engagement(_report(), embedded=True)
    assert "<!doctype" not in frag.lower()
    assert "<style>" in frag


def _fid(report):
    from noesis.audit.engagement_view import _finding_id
    item = report["verdicts"][0]
    return _finding_id(report["company"], item["verdict"])


def test_dispose_persists_and_seals_into_the_trail(tmp_path):
    from noesis.audit import trail
    from noesis.audit.disposition import load as load_dispositions
    from noesis.audit.engagement_view import dispose, engagement_state

    dispo = tmp_path / "dispositions.json"
    tr = tmp_path / "trail.jsonl"
    fid = _fid(_report())

    out = dispose(fid, "unadjusted", "real understatement",
                  dispo_path=dispo, trail_path=tr)
    assert out["ok"] is True and out["trail"]["ok"] is True
    # Persisted to the disposition store...
    assert load_dispositions(dispo)[fid]["status"] == "unadjusted"
    # ...and sealed as a hash-chained decision.
    events = trail.read_events(tr)
    assert events[-1]["finding_id"] == fid and events[-1]["status"] == "unadjusted"
    assert events[-1]["actor"] == "engagement_view"

    # A second decision extends the chain and it still verifies.
    dispose(fid, "cleared", dispo_path=dispo, trail_path=tr)
    state = engagement_state(dispo_path=dispo, trail_path=tr)
    assert state["trail"]["ok"] is True and state["trail"]["entries"] == 2
    assert state["dispositions"][fid]["status"] == "cleared"


def test_dispose_rejects_unknown_status(tmp_path):
    import pytest as _pt
    from noesis.audit.engagement_view import dispose
    with _pt.raises(ValueError):
        dispose(_fid(_report()), "not_a_status",
                dispo_path=tmp_path / "d.json", trail_path=tmp_path / "t.jsonl")


def test_operable_render_shows_controls_and_reflects_saved_dispositions():
    report = _report()
    fid = _fid(report)
    html = render_engagement(report, operable=True,
                             dispositions={fid: {"status": "cleared", "note": "ok"}})
    assert 'class="disp"' in html and f'data-fid="{fid}"' in html
    assert "<select" in html and 'value="unadjusted"' in html   # status options
    assert "selected>cleared" in html                            # saved status preselected
    assert "trailbadge" in html and "chain intact" in html
    # Static (non-operable) render has no disposition controls.
    assert 'class="disp"' not in render_engagement(report)


def test_http_round_trip_records_disposition(tmp_path):
    import json
    import threading
    import urllib.request
    from http.server import ThreadingHTTPServer
    from noesis.audit.engagement_view import make_handler

    report = _report()
    fid = _fid(report)
    dispo, tr = tmp_path / "d.json", tmp_path / "t.jsonl"
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(report, dispo, tr))
    port = httpd.server_address[1]
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    try:
        base = f"http://127.0.0.1:{port}"
        page = urllib.request.urlopen(base + "/").read().decode()
        assert "Engagement — Acme" in page and 'class="disp"' in page

        req = urllib.request.Request(
            base + "/api/dispose", method="POST",
            data=json.dumps({"finding_id": fid, "status": "adjusted",
                             "note": "client will fix"}).encode(),
            headers={"Content-Type": "application/json"})
        resp = json.loads(urllib.request.urlopen(req).read())
        assert resp["ok"] is True and resp["trail"]["ok"] is True

        state = json.loads(urllib.request.urlopen(base + "/api/state").read())
        assert state["dispositions"][fid]["status"] == "adjusted"
        assert state["trail"]["entries"] == 1
        # Reopening the page preselects the saved disposition.
        assert "selected>adjusted" in urllib.request.urlopen(base + "/").read().decode()
    finally:
        httpd.shutdown()
        httpd.server_close()


def test_sad_aggregates_unadjusted_against_materiality(tmp_path):
    from noesis.audit.engagement_view import dispose, sad

    dispo, tr = tmp_path / "d.json", tmp_path / "t.jsonl"
    report = _report()
    fid = _fid(report)  # the $1,200 CLASH exception (the only candidate misstatement)

    # Nothing disposed: one candidate, nothing accumulates yet.
    s0 = sad(report, 1_000_000, dispo_path=dispo)
    assert s0["candidates"] == 1 and s0["disposed"] == 0
    assert s0["total_unadjusted"] == 0.0
    assert s0["conclusion"] is None and s0["open_count"] == 1

    # Dispositioned unadjusted: it accumulates; immaterial against $1M.
    dispose(fid, "unadjusted", dispo_path=dispo, trail_path=tr)
    s1 = sad(report, 1_000_000, dispo_path=dispo)
    assert s1["total_unadjusted"] == 1200.0 and s1["disposed"] == 1
    assert s1["conclusion"] == "immaterial"
    # Tighten materiality below the amount -> material.
    assert sad(report, 1000, dispo_path=dispo)["conclusion"] == "material"

    # Cleared removes it from the SAD.
    dispose(fid, "cleared", dispo_path=dispo, trail_path=tr)
    assert sad(report, 1000, dispo_path=dispo)["total_unadjusted"] == 0.0


def test_operable_render_includes_the_sad_panel():
    html = render_engagement(_report(), operable=True, dispositions={})
    assert 'id="materiality"' in html and 'id="sad"' in html
    assert "/api/sad?materiality=" in html          # SAD fetched live from the server
    assert 'id="sad"' not in render_engagement(_report())   # not in the static view


def test_http_sad_endpoint_tracks_dispositions(tmp_path):
    import json
    import threading
    import urllib.request
    from http.server import ThreadingHTTPServer
    from noesis.audit.engagement_view import make_handler

    report = _report()
    fid = _fid(report)
    dispo, tr = tmp_path / "d.json", tmp_path / "t.jsonl"
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(report, dispo, tr))
    port = httpd.server_address[1]
    threading.Thread(target=httpd.serve_forever, daemon=True).start()

    def get_sad(m):
        return json.loads(urllib.request.urlopen(
            f"http://127.0.0.1:{port}/api/sad?materiality={m}").read())

    try:
        assert get_sad(1_000_000)["total_unadjusted"] == 0.0
        req = urllib.request.Request(
            f"http://127.0.0.1:{port}/api/dispose", method="POST",
            data=json.dumps({"finding_id": fid, "status": "unadjusted"}).encode(),
            headers={"Content-Type": "application/json"})
        urllib.request.urlopen(req)
        assert get_sad(1_000_000)["total_unadjusted"] == 1200.0
        assert get_sad(1_000_000)["conclusion"] == "immaterial"
        assert get_sad(1000)["conclusion"] == "material"
    finally:
        httpd.shutdown()
        httpd.server_close()


_ACL = Path("data/external/audit/acl_sample/extracted/ACL_Rockwood/ACL_Rockwood.ACL")


@pytest.mark.skipif(not _ACL.exists(), reason="Rockwood corpus not present")
def test_renders_real_rockwood_engagement():
    from noesis.audit.engagement_view import build_engagement_view

    html = render_engagement(build_engagement_view())
    assert "Engagement — Rockwood" in html
    assert "Substantive testing" in html and "payables" in html
    assert html.count("<details") > 0
