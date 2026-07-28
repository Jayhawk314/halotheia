# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""audit — a whole-company-shaped evidence engine, graded per cycle.

This is the umbrella the per-cycle modules (revenue/AR, inventory, payables,
payroll, fixed assets, cash, financing, journal entries, financial statements)
plug into. An ``Engagement`` holds one company's trial balance, subledgers, and
prior year; a labeled benchmark may also carry an ``answer_key`` of seeded
misstatements. The bundled labels grade the local reconstruction and are not a
field-accuracy claim.

Every module emits canonical ``SeamVerdict`` receipts; ``run_audit`` scores those
findings against the answer key and returns a structured report.

    from noesis.audit import build_apollo, run_audit
    report = run_audit(build_apollo())

or, as a CLI:

    python -m noesis.audit
"""

from noesis.audit.apollo import apollo_engagement
from noesis.audit.engagement import Engagement, Misstatement, grade
from noesis.audit.reconstruct import build_apollo
from noesis.audit.run import audit, run_audit, to_verdict, write_receipts

__all__ = [
    "Engagement",
    "Misstatement",
    "apollo_engagement",
    "audit",
    "build_apollo",
    "grade",
    "run_audit",
    "to_verdict",
    "write_receipts",
]
