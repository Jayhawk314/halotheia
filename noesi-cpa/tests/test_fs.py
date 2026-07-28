# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""Tests for the fs forensic screen: math, refusal, canonical receipts, panel.

All offline — no network. The live EDGAR path is exercised by hand via
``python -m noesis.fs`` (see noesis/fs/README.md).
"""

from __future__ import annotations

import pytest

from noesis.fs.fixtures import labeled_panel
from noesis.fs.first_result import run as first_result_run
from noesis.fs.models import (
    Financials,
    M_THRESHOLD,
    beneish_m,
    missing_mscore_fields,
)
from noesis.fs.panel import run_panel
from noesis.fs.verdicts import beneish_verdict, screen


def _clean_pair() -> tuple[Financials, Financials]:
    cases = {c.name: c for c in labeled_panel()}
    c = cases["clean_a"]
    return c.current, c.prior


def _manip_pair() -> tuple[Financials, Financials]:
    cases = {c.name: c for c in labeled_panel()}
    c = cases["manip_a"]
    return c.current, c.prior


def test_beneish_flags_manipulator_and_clears_clean() -> None:
    ct, cp = _clean_pair()
    mt, mp = _manip_pair()
    assert beneish_m(ct, cp) <= M_THRESHOLD          # clean profile: no flag
    assert beneish_m(mt, mp) > M_THRESHOLD           # manipulator profile: flag


def test_missing_input_refuses_instead_of_guessing() -> None:
    t, p = _manip_pair()
    blind = Financials(**{**t.__dict__, "cfo": None})  # drop one required line item
    assert beneish_m(blind, p) is None
    assert "cfo" in missing_mscore_fields(blind, p)
    v = beneish_verdict("blind", t.fy, blind, p)
    assert v.verdict == "ORPHAN" and v.sources == ("as_reported",)


def test_flag_is_advisory_tension_never_clash() -> None:
    mt, mp = _manip_pair()
    v = beneish_verdict("manip_a", mt.fy, mt, mp)
    assert v.verdict == "TENSION"                    # a hit is advisory, not a conviction
    assert v.score > 0
    ct, cp = _clean_pair()
    assert beneish_verdict("clean_a", ct.fy, ct, cp).verdict == "AGREE"


def test_screen_emits_valid_canonical_receipts() -> None:
    mt, mp = _manip_pair()
    verdicts = screen("manip_a", mt.fy, mt, mp)
    assert {v.key[2] for v in verdicts} == {"beneish", "altman"}
    assert all(len(v.receipt_id) == 64 for v in verdicts)          # content-addressed
    # Every verdict round-trips through the tamper-evident envelope.
    for v in verdicts:
        from noesis.seam.verdict import SeamVerdict
        assert SeamVerdict.from_dict(v.to_dict()).receipt_id == v.receipt_id


def test_panel_scoreboard_is_perfect_with_one_refusal() -> None:
    s = run_panel(labeled_panel())["score"]
    assert s["recall"] == 1.0 and s["specificity"] == 1.0 and s["precision"] == 1.0
    assert s["refused"] == 1        # the incomplete firm is set aside, not scored


def test_first_result_passes() -> None:
    r = first_result_run()
    assert r["score"]["precision"] == 1.0
    assert all(len(v.receipt_id) == 64 for v in r["verdicts"])


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-q"]))
