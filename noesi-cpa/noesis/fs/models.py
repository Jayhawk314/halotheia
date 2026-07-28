# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""models — the forensic scores, as pure functions over two years of financials.

Beneish M-score (1999): eight indices comparing year t to t-1; the model was fit
on SEC-sanctioned manipulators. M > -1.78 flags likely earnings manipulation.
Altman Z'' (book-value variant, no market data needed) flags financial distress.

Every input is a real statement line; when one is missing the score is ``None``
(refuse), never a fabricated number.
"""

from __future__ import annotations

from dataclasses import dataclass

_M_FIELDS = (
    "revenue", "cogs", "receivables", "current_assets", "ppe", "total_assets",
    "depreciation", "sga", "net_income", "cfo", "current_liabilities", "long_term_debt",
)


@dataclass(frozen=True)
class Financials:
    """One fiscal year of the line items the forensic models need ($, as reported)."""

    fy: int
    revenue: float | None = None
    cogs: float | None = None
    receivables: float | None = None
    current_assets: float | None = None
    ppe: float | None = None
    total_assets: float | None = None
    depreciation: float | None = None
    sga: float | None = None
    net_income: float | None = None
    cfo: float | None = None
    current_liabilities: float | None = None
    long_term_debt: float | None = None
    retained_earnings: float | None = None
    equity: float | None = None
    ebit: float | None = None


def mscore_inputs_complete(t: Financials, p: Financials) -> bool:
    return all(getattr(t, f) is not None for f in _M_FIELDS) and all(
        getattr(p, f) is not None for f in _M_FIELDS
    )


def missing_mscore_fields(t: Financials, p: Financials) -> list[str]:
    """Which M-score inputs are absent — the honest reason a screen must refuse."""
    miss = [f for f in _M_FIELDS if getattr(t, f) is None]
    miss += [f"prior.{f}" for f in _M_FIELDS if getattr(p, f) is None]
    return miss


def beneish_m(t: Financials, p: Financials) -> float | None:
    """Beneish M-score from year t and prior year p; None if inputs are incomplete."""
    if not mscore_inputs_complete(t, p):
        return None
    try:
        dsri = (t.receivables / t.revenue) / (p.receivables / p.revenue)
        gmi = ((p.revenue - p.cogs) / p.revenue) / ((t.revenue - t.cogs) / t.revenue)
        aqi = (1 - (t.current_assets + t.ppe) / t.total_assets) / (
            1 - (p.current_assets + p.ppe) / p.total_assets
        )
        sgi = t.revenue / p.revenue
        depi = (p.depreciation / (p.depreciation + p.ppe)) / (
            t.depreciation / (t.depreciation + t.ppe)
        )
        sgai = (t.sga / t.revenue) / (p.sga / p.revenue)
        lvgi = ((t.long_term_debt + t.current_liabilities) / t.total_assets) / (
            (p.long_term_debt + p.current_liabilities) / p.total_assets
        )
        tata = (t.net_income - t.cfo) / t.total_assets
    except ZeroDivisionError:
        return None
    return (
        -4.84
        + 0.920 * dsri
        + 0.528 * gmi
        + 0.404 * aqi
        + 0.892 * sgi
        + 0.115 * depi
        - 0.172 * sgai
        + 4.679 * tata
        - 0.327 * lvgi
    )


M_THRESHOLD = -1.78  # above this: likely manipulator


ALTMAN_FLOOR = 1.1  # below this: distress zone


def altman_z2(t: Financials) -> float | None:
    """Altman Z'' (book-value, non-manufacturer safe) — distress if < 1.1."""
    need = (t.current_assets, t.current_liabilities, t.total_assets,
            t.retained_earnings, t.ebit, t.equity)
    liabilities = None
    if t.total_assets is not None and t.equity is not None:
        liabilities = t.total_assets - t.equity
    if any(v is None for v in need) or not liabilities:
        return None
    x1 = (t.current_assets - t.current_liabilities) / t.total_assets
    x2 = t.retained_earnings / t.total_assets
    x3 = t.ebit / t.total_assets
    x4 = t.equity / liabilities
    return 6.56 * x1 + 3.26 * x2 + 6.72 * x3 + 1.05 * x4
