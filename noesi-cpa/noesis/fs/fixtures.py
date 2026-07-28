# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""fixtures — labeled firm-years for the Beneish mechanism scoreboard.

**These are illustrative profiles, not real filings.** They are constructed to
exercise the Beneish indices: the ``manip_*`` firms carry the classic signature
(receivables outrunning sales, a sales surge, and accruals diverging from cash
flow); the ``clean_*`` firms hold their ratios stable. One case is deliberately
missing a line item so the panel must *refuse* it rather than guess.

The point of this panel is to prove the mechanism reproduces the published
threshold behavior with precision/recall you can check — exactly like the AP and
audit benchmarks. The **real, non-synthetic** path is ``python -m noesis.fs``,
which pulls as-reported figures live from SEC EDGAR (see ``README.md``).
"""

from __future__ import annotations

from noesis.fs.models import Financials
from noesis.fs.panel import Case


def _fin(fy: int, **kw) -> Financials:
    return Financials(fy=fy, **kw)


# --- clean firms: ratios stable, accruals modest -> M well below -1.78 --------
_CLEAN_A = Case(
    "clean_a", "clean",
    current=_fin(2020, revenue=1080, cogs=650, receivables=108, current_assets=430,
                 ppe=520, total_assets=1050, depreciation=52, sga=162, net_income=130,
                 cfo=150, current_liabilities=210, long_term_debt=205,
                 retained_earnings=300, equity=600, ebit=180),
    prior=_fin(2019, revenue=1000, cogs=600, receivables=100, current_assets=400,
               ppe=500, total_assets=1000, depreciation=50, sga=150, net_income=120,
               cfo=140, current_liabilities=200, long_term_debt=200,
               retained_earnings=250, equity=560, ebit=170),
)
_CLEAN_B = Case(
    "clean_b", "clean",
    current=_fin(2020, revenue=2150, cogs=1300, receivables=215, current_assets=860,
                 ppe=1000, total_assets=2100, depreciation=100, sga=320, net_income=250,
                 cfo=300, current_liabilities=420, long_term_debt=400,
                 retained_earnings=600, equity=1150, ebit=360),
    prior=_fin(2019, revenue=2000, cogs=1200, receivables=200, current_assets=800,
               ppe=960, total_assets=2000, depreciation=96, sga=300, net_income=230,
               cfo=280, current_liabilities=400, long_term_debt=390,
               retained_earnings=500, equity=1080, ebit=340),
)

# --- manipulator firms: receivables/sales surge, accruals >> cash -> M > -1.78 -
_MANIP_A = Case(
    "manip_a", "fraud",
    current=_fin(2020, revenue=1400, cogs=880, receivables=210, current_assets=560,
                 ppe=520, total_assets=1200, depreciation=48, sga=196, net_income=200,
                 cfo=90, current_liabilities=260, long_term_debt=240,
                 retained_earnings=300, equity=650, ebit=260),
    prior=_fin(2019, revenue=1000, cogs=600, receivables=100, current_assets=400,
               ppe=500, total_assets=1000, depreciation=50, sga=150, net_income=120,
               cfo=130, current_liabilities=200, long_term_debt=200,
               retained_earnings=250, equity=560, ebit=170),
)
_MANIP_B = Case(
    "manip_b", "fraud",
    current=_fin(2020, revenue=2900, cogs=1850, receivables=460, current_assets=1150,
                 ppe=1040, total_assets=2450, depreciation=96, sga=406, net_income=420,
                 cfo=170, current_liabilities=560, long_term_debt=520,
                 retained_earnings=560, equity=1200, ebit=520),
    prior=_fin(2019, revenue=2000, cogs=1200, receivables=200, current_assets=800,
               ppe=1000, total_assets=2000, depreciation=100, sga=300, net_income=240,
               cfo=260, current_liabilities=400, long_term_debt=400,
               retained_earnings=500, equity=1080, ebit=340),
)

# --- a firm missing an input: the panel must refuse it, not guess ------------
_INCOMPLETE = Case(
    "incomplete_x", "fraud",
    current=_fin(2020, revenue=1400, cogs=880, receivables=210, current_assets=560,
                 ppe=520, total_assets=1200, depreciation=48, sga=196, net_income=200,
                 cfo=None, current_liabilities=260, long_term_debt=240),  # cfo missing
    prior=_fin(2019, revenue=1000, cogs=600, receivables=100, current_assets=400,
               ppe=500, total_assets=1000, depreciation=50, sga=150, net_income=120,
               cfo=130, current_liabilities=200, long_term_debt=200),
)


def labeled_panel() -> list[Case]:
    """The illustrative fraud/clean panel (+ one refusal)."""
    return [_CLEAN_A, _CLEAN_B, _MANIP_A, _MANIP_B, _INCOMPLETE]
