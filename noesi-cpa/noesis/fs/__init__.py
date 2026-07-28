# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""fs — financial-statement forensics, the top of the audit on public data.

Unlike the AP module (real payments, no labels), this one can finally produce a
*real accuracy number*: it computes published forensic models — Beneish M-score,
Altman Z'' — from real SEC/EDGAR financials, and grades them against known
outcomes (SEC-charged frauds vs clean peers). Correlation, not proof: these
models flag firms for scrutiny, they do not convict. And when a filing is missing
an input, the model **refuses** rather than guess — the same honesty gate as
everywhere else.

EDGAR's machine-readable XBRL only reaches back to ~2009, so classic pre-XBRL
frauds (Enron, WorldCom) live in ``fixtures`` as clearly-labeled illustrations;
the graded panel is built from live-pulled, frozen, verifiable filings.
"""

from noesis.fs.models import (
    ALTMAN_FLOOR,
    Financials,
    M_THRESHOLD,
    altman_z2,
    beneish_m,
    missing_mscore_fields,
    mscore_inputs_complete,
)
from noesis.fs.panel import Case, panel_rows, run_panel
from noesis.fs.score import score_panel
from noesis.fs.verdicts import altman_verdict, beneish_verdict, screen

__all__ = [
    "ALTMAN_FLOOR",
    "Case",
    "Financials",
    "M_THRESHOLD",
    "altman_verdict",
    "altman_z2",
    "beneish_m",
    "beneish_verdict",
    "missing_mscore_fields",
    "mscore_inputs_complete",
    "panel_rows",
    "run_panel",
    "score",
    "score_panel",
    "screen",
]


# ``score`` kept as a convenience alias for the panel scorer.
score = score_panel
