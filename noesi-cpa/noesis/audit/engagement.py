# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""engagement — one company's books, its answer key, and per-cycle grading.

Domain-blind container the audit modules read from and score against. A
``Misstatement`` is one seeded error in a teaching case (its cycle, the accounts
and assertion it hits, direction, amount, and a stable id). A module claims it
found a labeled target by emitting that id; ``grade`` then reports, per cycle,
how many labeled targets were caught and which claimed ids are outside the key.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

# The audit cycles the modules cover.
CYCLES = (
    "revenue_ar", "payables", "inventory", "payroll", "fixed_assets", "cash",
    "financing", "journal_entries", "financial_statements",
)


@dataclass(frozen=True)
class Misstatement:
    """One labeled benchmark target a module should surface."""

    id: str                      # stable key, e.g. "AR-1"
    cycle: str                   # one of CYCLES
    accounts: tuple[str, ...]    # accounts affected
    assertion: str               # existence, completeness, valuation, cutoff, rights, ...
    direction: str               # "overstated" | "understated" | "misclassified"
    description: str
    amount: float | None = None  # filled from the casebook / real data when available
    finding_kind: Literal["exception", "risk"] = "exception"


@dataclass
class Engagement:
    """A company under audit: its books, prior year, subledgers, and answer key."""

    company: str
    fye: str                                   # fiscal year end, e.g. "2014-12-31"
    trial_balance: dict[str, float] = field(default_factory=dict)   # account -> signed balance
    prior_trial_balance: dict[str, float] = field(default_factory=dict)
    subledgers: dict[str, list] = field(default_factory=dict)       # e.g. {"ap": [...], "ar": [...]}
    answer_key: list[Misstatement] = field(default_factory=list)
    reconstructed: bool = False                # True when balances are modeled, not the real file

    def key_by_cycle(self, cycle: str) -> list[Misstatement]:
        return [m for m in self.answer_key if m.cycle == cycle]


def grade(
    caught_ids: set[str],
    answer_key: list[Misstatement],
    *,
    cycle: str | None = None,
    finding_kind: Literal["exception", "risk"] | None = None,
) -> dict:
    """Score a module's caught-misstatement ids against the key (optionally one cycle)."""
    key = [
        m for m in answer_key
        if (cycle is None or m.cycle == cycle)
        and (finding_kind is None or m.finding_kind == finding_kind)
    ]
    key_ids = {m.id for m in key}
    real = caught_ids & key_ids
    false_pos = caught_ids - key_ids
    return {
        "cycle": cycle or "all",
        "seeded": len(key_ids),
        "caught": len(real),
        "missed": sorted(key_ids - real),
        "false_positives": sorted(false_pos),
        "recall": len(real) / len(key_ids) if key_ids else None,
    }
