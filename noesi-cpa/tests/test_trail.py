# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""Tests for the tamper-evident decision trail (hash-chained disposition log)."""

from __future__ import annotations

from noesis.audit import trail


def test_append_links_and_verifies_intact(tmp_path) -> None:
    p = tmp_path / "trail.jsonl"
    e0 = trail.append(p, {"finding_id": "a", "status": "unadjusted"}, actor="studio")
    e1 = trail.append(p, {"finding_id": "b", "status": "cleared"}, actor="agent")
    assert e0["seq"] == 0 and e1["seq"] == 1
    assert e1["prev_hash"] == e0["entry_hash"]        # chained
    r = trail.verify(p)
    assert r["ok"] and r["entries"] == 2 and r["broken_at"] is None
    events = trail.read_events(p)
    assert [x["finding_id"] for x in events] == ["a", "b"]
    assert events[0]["actor"] == "studio" and events[1]["actor"] == "agent"


def test_alteration_is_detected(tmp_path) -> None:
    p = tmp_path / "t.jsonl"
    trail.append(p, {"finding_id": "a", "status": "unadjusted"})
    trail.append(p, {"finding_id": "b", "status": "cleared"})
    lines = p.read_text(encoding="utf-8").splitlines()
    lines[0] = lines[0].replace("unadjusted", "adjusted")   # rewrite a past decision
    p.write_text("\n".join(lines) + "\n", encoding="utf-8")
    r = trail.verify(p)
    assert r["ok"] is False and r["broken_at"] == 0


def test_deletion_of_a_middle_entry_is_detected(tmp_path) -> None:
    p = tmp_path / "t.jsonl"
    for k in ("a", "b", "c"):
        trail.append(p, {"finding_id": k, "status": "waived"})
    lines = p.read_text(encoding="utf-8").splitlines()
    del lines[1]                                             # drop the middle decision
    p.write_text("\n".join(lines) + "\n", encoding="utf-8")
    assert trail.verify(p)["ok"] is False


def test_empty_trail_is_valid(tmp_path) -> None:
    assert trail.verify(tmp_path / "none.jsonl")["ok"] is True


if __name__ == "__main__":
    import pytest
    raise SystemExit(pytest.main([__file__, "-q"]))
