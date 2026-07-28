# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""model — the vocabulary of a payment register and its exceptions.

A ``Record`` is one paid invoice as it appears in the AP register — everything a
recovery auditor is handed. A ``Finding`` is one exception with the exact records
that implicate it and the dollars at risk, so every flag is auditable back to the
rows that produced it (the receipt).

``canonical_invoice`` is the small honest engine behind duplicate detection: it
normalizes formatting (case, separators, leading zeros) so that ``INV-0045``,
``inv 45`` and ``INV000045`` collapse to one identity — while ``INV46`` stays
distinct. Real duplicates hide behind reformatting; coincidences do not.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

_NONALNUM = re.compile(r"[^0-9A-Za-z]")
_DIGITS = re.compile(r"\d+")

# Each exception maps to the canonical seam vocabulary: a duplicate/split/overbill
# is a CLASH (records that cannot all be legitimately true); a missing PO or
# receipt is an ORPHAN (no counterpart to compare against — investigate, don't guess).
FINDING_VERDICT = {
    "DUPLICATE": "CLASH",
    "SPLIT": "CLASH",
    "OVERBILL": "CLASH",
    "NO_PO": "ORPHAN",
    "NO_RECEIPT": "ORPHAN",
}


@dataclass(frozen=True)
class Record:
    id: int
    vendor: str
    invoice_no: str
    amount: float          # dollars paid
    day: int               # days since start of the register window
    po_id: str | None = None
    po_amount: float | None = None
    received: bool = True   # was a goods-receipt matched


@dataclass(frozen=True)
class Finding:
    kind: str                     # DUPLICATE | SPLIT | OVERBILL | NO_PO | NO_RECEIPT
    record_ids: tuple[int, ...]
    amount_at_risk: float
    detail: str = ""

    @property
    def key(self) -> tuple:
        """Identity for grading: the exception type plus the records it names."""
        return (self.kind, tuple(sorted(self.record_ids)))


def canonical_invoice(raw: str) -> str:
    """Collapse formatting so reformatted duplicates share one identity."""
    stripped = _NONALNUM.sub("", raw).upper()
    return _DIGITS.sub(lambda m: str(int(m.group())), stripped)  # drop leading zeros per digit run
