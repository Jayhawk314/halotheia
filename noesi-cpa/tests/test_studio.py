# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""Tests for the audit studio (the operable control panel).

Unit-tests the query→params parsing and the page, plus proof that a lever
genuinely recomputes the ledger. The HTTP server itself is stdlib and not
exercised here (no socket in tests).
"""

from __future__ import annotations

from noesis.audit.ledger import collect
from noesis.audit.studio import _PAGE, _params


def test_params_parses_types_and_ignores_bad() -> None:
    q = {"materiality": ["50000"], "dup_window": ["30"], "overbill_tol": ["0.01"],
         "benford_marginal": [""], "junk": ["x"]}
    assert _params(q) == {"materiality": 50000.0, "dup_window": 30, "overbill_tol": 0.01}
    assert _params({"materiality": ["not-a-number"]}) == {}   # bad value ignored, not fatal
    assert _params({}) == {}


def test_page_exposes_every_lever_and_the_api() -> None:
    for tok in ("Audit Studio", 'id="materiality"', 'id="overbill_tol"',
                'id="dup_window"', 'id="benford_marginal"', "/api/run", "Refused / Not Concluded"):
        assert tok in _PAGE


def test_materiality_lever_actually_recomputes() -> None:
    base = collect(params={"materiality": 0})["summary"]
    high = collect(params={"materiality": 10 ** 12})["summary"]  # trivial floor above every finding
    assert high["total"] < base["total"]           # exceptions dropped below the clearly-trivial floor
    assert high["trivial_excluded"] > 0
    # advisory (TENSION) signals always survive the trivial cut
    assert high["by_verdict"].get("TENSION", 0) == base["by_verdict"].get("TENSION", 0)


if __name__ == "__main__":
    import pytest
    raise SystemExit(pytest.main([__file__, "-q"]))
