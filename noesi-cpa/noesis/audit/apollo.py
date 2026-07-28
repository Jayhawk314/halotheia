# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""apollo — the local Apollo-shaped benchmark manifest.

Apollo Shoes is a whole-company teaching case used to practice the audit
process. This package does not reproduce or validate its licensed workpapers;
the labels below are the expected targets for the local reconstruction.

The licensed casebook is not bundled and this repository does not contain a
source-to-label provenance manifest.  The list below is therefore the label
manifest for the local reconstruction, not a claim that all 18 labels have been
independently verified against a particular casebook edition.
"""

from __future__ import annotations

from noesis.audit.engagement import Engagement, Misstatement

# Local benchmark labels, by audit cycle.
ANSWER_KEY = [
    Misstatement("AR-1", "revenue_ar", ("Sales", "Accounts Receivable"), "cutoff",
                 "overstated", "Year-end sales recorded for goods not shipped until next period"),
    Misstatement("AR-2", "revenue_ar", ("Allowance for Doubtful Accounts", "Accounts Receivable"),
                 "valuation", "overstated",
                 "Allowance for doubtful accounts understated; uncollectible balances not reserved"),
    Misstatement("AR-3", "revenue_ar", ("Sales Returns", "Accounts Receivable"), "completeness",
                 "overstated", "Post-year-end sales returns not accrued"),
    Misstatement("CONF-1", "revenue_ar", ("Accounts Receivable", "Sales"), "existence",
                 "overstated", "Customer confirmation disputes recorded receivable balance"),
    Misstatement("INV-1", "inventory", ("Inventory", "Cost of Goods Sold"), "valuation",
                 "overstated", "Obsolete inventory not written down to net realizable value"),
    Misstatement("INV-2", "inventory", ("Inventory",), "cutoff", "overstated",
                 "Inventory cutoff / goods-in-transit error overstates ending inventory"),
    Misstatement("COUNT-1", "inventory", ("Inventory",), "existence", "overstated",
                 "Physical count shortage vs perpetual records"),
    Misstatement("AP-1", "payables", ("Accounts Payable", "Cost of Goods Sold"), "completeness",
                 "understated", "Unrecorded accounts payable (liabilities understated)"),
    Misstatement("AP-2", "payables", ("Cash", "Accounts Payable"), "occurrence",
                 "overstated", "Duplicate payment: one invoice paid on two checks"),
    Misstatement("AP-3", "payables", ("Cash",), "occurrence", "misclassified",
                 "Split payment structured under the approval threshold"),
    Misstatement("TIE-1", "payables", ("Accounts Payable",), "completeness", "understated",
                 "AP subledger does not agree to the general ledger control account"),
    Misstatement("PR-1", "payroll", ("Wages Payable", "Payroll Expense"), "completeness",
                 "understated", "Accrued wages and bonuses payable not recorded"),
    Misstatement("FA-1", "fixed_assets", ("Depreciation Expense", "Accumulated Depreciation"),
                 "valuation", "understated", "Depreciation expense under-recorded"),
    Misstatement("FA-2", "fixed_assets", ("Property Plant and Equipment",), "existence",
                 "overstated", "Disposed/retired asset still carried on the fixed-asset register"),
    Misstatement("FIN-1", "financing", ("Interest Payable", "Interest Expense"), "completeness",
                 "understated", "Accrued interest on debt not recorded"),
    Misstatement("PPD-1", "revenue_ar", ("Prepaid Insurance", "Insurance Expense"), "valuation",
                 "overstated", "Prepaid insurance not amortized"),
    Misstatement("CASH-1", "cash", ("Cash",), "existence", "overstated",
                 "Bank reconciliation items unresolved; cash overstated"),
    Misstatement("JE-1", "journal_entries", ("Sales", "Accounts Receivable"), "occurrence",
                 "overstated", "Fictitious round-dollar revenue posted via a manual top-side entry",
                 finding_kind="risk"),
]


def apollo_engagement() -> Engagement:
    """An empty Apollo-shaped engagement carrying the local benchmark labels."""
    return Engagement(
        company="Apollo Shoes, Inc.",
        fye="2014-12-31",
        answer_key=list(ANSWER_KEY),
        reconstructed=True,
    )
