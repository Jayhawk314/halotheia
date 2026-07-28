# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""aletheia — a grammar in which unverified claims cannot sound verified.

A model-agnostic clarity layer: assertions become typed Claim objects, a deterministic
judge (never an LLM) issues verdicts with receipts, unverified premises mechanically
poison whatever is built on them, and honesty becomes a per-speaker track record.
"""

from .algebra import Composition, compose
from .claims import CONFIDENCE_WORDS, Claim, new_claim
from .coherence import check as coherence_check
from .evidence import Evidence, hash_content
from .judge import AGREE, HOLLOW, NOT_ASSESSED, ORPHAN, REJECT, Verdict, judge, judge_and_record
from .ledger import Ledger

__all__ = [
    "AGREE", "HOLLOW", "NOT_ASSESSED", "ORPHAN", "REJECT",
    "CONFIDENCE_WORDS", "Claim", "Composition", "Evidence", "Ledger", "Verdict",
    "coherence_check", "compose", "hash_content", "judge", "judge_and_record", "new_claim",
]
