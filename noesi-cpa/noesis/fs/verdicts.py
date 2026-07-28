# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""verdicts -- map a forensic financial screen into the canonical seam envelope.

A forensic model is a **seam between two sources**: management's *as-reported*
statements and an independent statistical benchmark -- Beneish's non-manipulator
profile, Altman's solvency profile. Agreement means the reported numbers cohere
with the benchmark; a flag is advisory **TENSION**, never CLASH: these models
point at a firm for scrutiny, they do not convict, so noesi deliberately refuses
to promote a hit into a contradiction. When an input line item is missing the
benchmark cannot be computed at all, so the screen **refuses** -- an ORPHAN with
a single observed side -- rather than fabricate a number.

Every screen therefore leaves the same tamper-evident ``SeamVerdict`` receipt
the GRID/SEC/CHEM/SILICON/AP monitors emit.
"""

from __future__ import annotations

from noesis.fs.models import (
    ALTMAN_FLOOR,
    Financials,
    M_THRESHOLD,
    altman_z2,
    beneish_m,
    missing_mscore_fields,
)
from noesis.seam.verdict import SeamVerdict

_DOMAIN = "fs_forensics"
_AS_REPORTED = "as_reported"


def beneish_verdict(name: str, fy: int, t: Financials, p: Financials) -> SeamVerdict:
    """Beneish M-score screen for earnings manipulation (year t vs prior p)."""
    key = (name, fy, "beneish")
    m = beneish_m(t, p)
    if m is None:
        return SeamVerdict(
            domain=_DOMAIN, key=key, verdict="ORPHAN",
            policy="fs.beneish_m_1999", sources=(_AS_REPORTED,),
            reason="Beneish inputs incomplete; manipulation benchmark not computable "
                   "-- alternative procedures required",
            evidence={"missing": missing_mscore_fields(t, p), "fy": fy},
        )
    flagged = m > M_THRESHOLD
    return SeamVerdict(
        domain=_DOMAIN, key=key,
        verdict="TENSION" if flagged else "AGREE",
        policy="fs.beneish_m_1999",
        sources=(_AS_REPORTED, "beneish_1999"),
        score=round(max(0.0, m - M_THRESHOLD), 4),
        reason=(
            f"Beneish M {m:.3f} > {M_THRESHOLD}: statements fit an earnings-manipulator "
            "profile -- flag for scrutiny, not a conclusion"
            if flagged else
            f"Beneish M {m:.3f} <= {M_THRESHOLD}: no manipulation flag "
            "-- not proof the statements are clean"
        ),
        evidence={"m": round(m, 4), "threshold": M_THRESHOLD, "flagged": flagged, "fy": fy},
    )


def altman_verdict(name: str, fy: int, t: Financials) -> SeamVerdict:
    """Altman Z'' distress screen (single-period solvency profile)."""
    key = (name, fy, "altman")
    z = altman_z2(t)
    if z is None:
        return SeamVerdict(
            domain=_DOMAIN, key=key, verdict="ORPHAN",
            policy="fs.altman_z2", sources=(_AS_REPORTED,),
            reason="Altman Z'' inputs incomplete; distress benchmark not computable",
            evidence={"fy": fy},
        )
    distress = z < ALTMAN_FLOOR
    return SeamVerdict(
        domain=_DOMAIN, key=key,
        verdict="TENSION" if distress else "AGREE",
        policy="fs.altman_z2",
        sources=(_AS_REPORTED, "altman_z2"),
        score=round(max(0.0, ALTMAN_FLOOR - z), 4),
        reason=(
            f"Altman Z'' {z:.2f} < {ALTMAN_FLOOR}: distress zone -- going-concern scrutiny"
            if distress else
            f"Altman Z'' {z:.2f} >= {ALTMAN_FLOOR}: outside the distress zone"
        ),
        evidence={"z": round(z, 4), "floor": ALTMAN_FLOOR, "distress": distress, "fy": fy},
    )


def screen(name: str, fy: int, t: Financials, p: Financials) -> list[SeamVerdict]:
    """Both forensic screens for one firm-year, as canonical receipts."""
    return [beneish_verdict(name, fy, t, p), altman_verdict(name, fy, t)]
