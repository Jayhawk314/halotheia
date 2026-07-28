# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""Tests for disposition + the Summary of Audit Differences."""

from __future__ import annotations

import pytest

from noesis.audit.disposition import (
    apply_dispositions,
    finding_id,
    set_disposition,
    summary_of_differences,
)


def _row(eng, dom, key, verdict, score, account=None):
    return {"engagement": eng, "domain": dom, "key": key, "verdict": verdict,
            "score": score, "reason": "r", "evidence": {"account": account} if account else {}}


def test_set_disposition_round_trip_and_validation() -> None:
    d: dict = {}
    set_disposition(d, "a|b|c", "unadjusted", "client declines")
    assert d["a|b|c"] == {"status": "unadjusted", "note": "client declines"}
    set_disposition(d, "a|b|c", "undisposed")          # clearing removes it
    assert "a|b|c" not in d
    with pytest.raises(ValueError):
        set_disposition(d, "x", "bogus")


def test_sad_aggregates_and_concludes_against_materiality() -> None:
    rows = [_row("E", "d", "k1", "CLASH", 100000), _row("E", "d", "k2", "ORPHAN", 60000),
            _row("E", "d", "k3", "TENSION", 0.02)]     # advisory: not a candidate misstatement
    rows[1]["evidence"]["finding_class"] = "PROVED_EXCEPTION"
    disp: dict = {}
    set_disposition(disp, finding_id(rows[0]), "unadjusted")
    set_disposition(disp, finding_id(rows[1]), "cleared")
    apply_dispositions(rows, disp)

    sad = summary_of_differences(rows, materiality=250000)
    assert sad["candidates"] == 2                       # the TENSION row is excluded
    assert sad["total_unadjusted"] == 100000 and len(sad["unadjusted"]) == 1
    assert sad["conclusion"] == "immaterial"            # 100k < 250k
    assert sad["clearly_trivial"] == 12500 and sad["performance_materiality"] == 187500
    # drop materiality below the aggregate -> the conclusion flips
    assert summary_of_differences(rows, materiality=90000)["conclusion"] == "material"


def test_sad_dedupes_rows_sharing_one_misstatement() -> None:
    rows = [_row("E", "d", "revenue · AR-1", "CLASH", 180000),
            _row("E", "d", "revenue · AR-1", "CLASH", 95000)]   # same finding id
    disp: dict = {}
    set_disposition(disp, finding_id(rows[0]), "unadjusted")
    apply_dispositions(rows, disp)                       # both rows get the disposition
    sad = summary_of_differences(rows, materiality=250000)
    assert sad["candidates"] == 1                        # one misstatement, not two
    assert len(sad["unadjusted"]) == 1 and sad["total_unadjusted"] == 275000


def test_sad_fails_closed_and_excludes_evidence_gap_orphans() -> None:
    proved = _row("E", "d", "proved", "CLASH", 1000)
    gap = _row("E", "d", "gap", "ORPHAN", 9000)
    gap["evidence"]["finding_class"] = "EXPECTED_BUT_MISSING"
    rows = [proved, gap]
    apply_dispositions(rows, {})
    pending = summary_of_differences(rows, materiality=5000)
    assert pending["candidates"] == 1
    assert pending["open_count"] == 1
    assert pending["conclusion"] is None

    dispositions = {}
    set_disposition(dispositions, finding_id(proved), "cleared")
    apply_dispositions(rows, dispositions)
    complete = summary_of_differences(rows, materiality=5000)
    assert complete["open_count"] == 0
    assert complete["conclusion"] == "immaterial"


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-q"]))
