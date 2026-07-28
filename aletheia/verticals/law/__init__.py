# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""aletheia-law: citation standing for legal drafting.

Deterministic pipeline: eyecite extraction -> CourtListener existence/text retrieval
(recorded as ledger access events) -> aletheia judge -> per-authority composition ->
a court-ready Certificate of Citation Verification.

Optional dependency: eyecite (pip install eyecite). Retrieval uses CourtListener
(Free Law Project). Its token enables exact batched citation verification and full
opinion text for quote checking; anonymous runs use a fail-closed search fallback.
"""
