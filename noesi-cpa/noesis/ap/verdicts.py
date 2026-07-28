# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""verdicts — map AP findings into the canonical seam envelope.

Ties this native domain into the same tamper-evident ``SeamVerdict`` the GRID/
SEC/CHEM/SILICON bridges emit, so an AP finding is receipted, deduplicated, and
audited by the identical fixed layer. A duplicate/split/overbill is a CLASH
between records (or invoice vs PO); missing PO/receipt is an ORPHAN with a single
observed side.
"""

from __future__ import annotations

from noesis.ap.model import FINDING_VERDICT, Finding
from noesis.seam.verdict import SeamVerdict

_DOMAIN = "ap_recovery"


def to_verdict(finding: Finding) -> SeamVerdict:
    verdict = FINDING_VERDICT[finding.kind]
    if finding.kind == "OVERBILL":
        rid = finding.record_ids[0]
        sources = (f"invoice:{rid}", f"po:{rid}")           # two sides of the clash
    elif verdict == "ORPHAN":
        sources = (f"invoice:{finding.record_ids[0]}",)     # exactly one observed side
    else:
        sources = tuple(f"record:{rid}" for rid in finding.record_ids)
    return SeamVerdict(
        domain=_DOMAIN,
        key=(finding.kind, *finding.record_ids),
        verdict=verdict,
        policy=f"ap.{finding.kind.lower()}_v1",
        sources=sources,
        score=round(finding.amount_at_risk, 2),
        reason=finding.detail,
        evidence={
            "record_ids": list(finding.record_ids),
            "amount_at_risk": round(finding.amount_at_risk, 2),
        },
    )
