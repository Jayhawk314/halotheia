# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""panel — grade the Beneish screen across a set of labeled firm-years.

Each ``Case`` is (name, label, current, prior). We compute the M-score, flag on
the published threshold, and score flags against labels with ``score_panel`` —
honestly setting aside firms we *could not* score (missing inputs) as refusals
that are neither credited nor penalized.
"""

from __future__ import annotations

from dataclasses import dataclass

from noesis.fs.models import Financials, M_THRESHOLD, beneish_m
from noesis.fs.score import score_panel


@dataclass(frozen=True)
class Case:
    name: str
    label: str  # 'fraud' | 'clean'
    current: Financials
    prior: Financials


def panel_rows(cases: list[Case]) -> list[dict]:
    rows = []
    for c in cases:
        m = beneish_m(c.current, c.prior)
        rows.append({
            "name": c.name,
            "label": c.label,
            "m": m,
            "flagged": (m > M_THRESHOLD) if m is not None else None,
        })
    return rows


def run_panel(cases: list[Case]) -> dict:
    rows = panel_rows(cases)
    return {"rows": rows, "score": score_panel(rows)}
