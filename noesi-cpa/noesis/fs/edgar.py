# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""edgar — pull real as-reported financials from SEC EDGAR XBRL.

Uses the free ``data.sec.gov`` company-facts API (XBRL, ~2009 onward). For each
concept it tries a list of us-gaap tags and takes the annual (``fp=FY``, 10-K/20-F)
value for the requested fiscal year, preferring the earliest-filed figure — i.e.
**as originally reported**, before any restatement corrected the fraud.
"""

from __future__ import annotations

import json
import urllib.request

from noesis.fs.models import Financials

_UA = {"User-Agent": "noesis-audit research (contact: jhawk314@gmail.com)"}
_ANNUAL = {"10-K", "10-K/A", "10-KT", "20-F", "20-F/A", "40-F"}

# us-gaap tag fallbacks per concept — filings differ in which they use.
_TAGS = {
    "revenue": ["RevenueFromContractWithCustomerExcludingAssessedTax", "Revenues",
                "SalesRevenueNet", "RevenueFromContractWithCustomerIncludingAssessedTax"],
    "cogs": ["CostOfGoodsAndServicesSold", "CostOfRevenue", "CostOfGoodsSold"],
    "receivables": ["AccountsReceivableNetCurrent", "ReceivablesNetCurrent"],
    "current_assets": ["AssetsCurrent"],
    "ppe": ["PropertyPlantAndEquipmentNet"],
    "total_assets": ["Assets"],
    "depreciation": ["DepreciationDepletionAndAmortization", "DepreciationAndAmortization",
                     "DepreciationAmortizationAndAccretionNet", "Depreciation"],
    "sga": ["SellingGeneralAndAdministrativeExpense", "GeneralAndAdministrativeExpense"],
    "net_income": ["NetIncomeLoss", "ProfitLoss"],
    "cfo": ["NetCashProvidedByUsedInOperatingActivities",
            "NetCashProvidedByUsedInOperatingActivitiesContinuingOperations"],
    "current_liabilities": ["LiabilitiesCurrent"],
    "long_term_debt": ["LongTermDebtNoncurrent", "LongTermDebt",
                       "LongTermDebtAndCapitalLeaseObligations"],
    "retained_earnings": ["RetainedEarningsAccumulatedDeficit"],
    "equity": ["StockholdersEquity",
               "StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest"],
    "ebit": ["OperatingIncomeLoss"],
}


def company_facts(cik: int | str) -> dict:
    cik10 = f"{int(cik):010d}"
    url = f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik10}.json"
    req = urllib.request.Request(url, headers=_UA)
    with urllib.request.urlopen(req, timeout=60) as resp:  # noqa: S310 — public SEC endpoint
        return json.load(resp)


def ticker_to_cik(ticker: str) -> int:
    """Resolve a stock ticker to its SEC CIK via the public ticker map."""
    url = "https://www.sec.gov/files/company_tickers.json"
    req = urllib.request.Request(url, headers=_UA)
    with urllib.request.urlopen(req, timeout=60) as resp:  # noqa: S310 — public SEC endpoint
        table = json.load(resp)
    want = ticker.strip().upper()
    for row in table.values():
        if row.get("ticker", "").upper() == want:
            return int(row["cik_str"])
    raise ValueError(f"ticker {ticker!r} not found in SEC ticker map")


def _pick(facts: dict, tag: str, fy: int) -> float | None:
    node = facts.get("facts", {}).get("us-gaap", {}).get(tag)
    if not node:
        return None
    usd = node.get("units", {}).get("USD")
    if not usd:
        return None
    cands = [e for e in usd if e.get("fp") == "FY" and e.get("fy") == fy and e.get("form") in _ANNUAL]
    if not cands:
        return None
    cands.sort(key=lambda e: e.get("filed", ""))  # earliest filed = as-reported
    return float(cands[0]["val"])


def _value(facts: dict, concept: str, fy: int) -> float | None:
    for tag in _TAGS[concept]:
        v = _pick(facts, tag, fy)
        if v is not None:
            return v
    return None


def financials(facts: dict, fy: int) -> Financials:
    return Financials(fy=fy, **{c: _value(facts, c, fy) for c in _TAGS})


def pull(cik: int | str, fy: int) -> tuple[Financials, Financials]:
    """Return (year t, year t-1) financials for a company, straight from EDGAR."""
    facts = company_facts(cik)
    return financials(facts, fy), financials(facts, fy - 1)
