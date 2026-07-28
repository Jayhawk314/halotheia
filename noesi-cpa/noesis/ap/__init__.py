# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""ap — forensic accounts-payable recovery, as a CLASH monitor.

A worked instance of the noesis monitor pattern for AP-recovery auditing: the
same FIXED honesty (canonical evidence, refuse-when-you-can't-compare, receipts)
plus AP-specific detectors that read a payment register and surface the money
that leaked past the ERP's own controls.

The thesis, in accounting terms, is the SEAM thesis: **the netted/merged view
hides the disagreement.** An AP subledger that ties to the GL still contains the
duplicate payment sitting in both; a per-line seam check is the only thing that
finds it. The honest control here is exactly what an ERP already does —
exact-invoice de-dup plus totals reconciliation — and the recovery is everything
that control leaves on the table.

The pure classes here (``generate_case``, the detectors, ``score``) carry all the
logic and run with no uxok, so the falsifiable first result is a dollar figure
you can defend today.
"""

from noesis.ap.checks import naive_controls, recover
from noesis.ap.model import Finding, Record, canonical_invoice
from noesis.ap.score import score
from noesis.ap.synthetic import APCase, generate_case

__all__ = [
    "APCase",
    "Finding",
    "Record",
    "canonical_invoice",
    "generate_case",
    "naive_controls",
    "recover",
    "score",
]
