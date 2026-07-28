# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""Session sheaf check v1 (GRAMMAR.md section 8).

All claims sharing (subject, relation) must agree on their objects across the whole
session — across speakers too: a model claim can be flagged against a user constraint.
Disagreement flags BOTH claims; the check never picks a winner.

Shape descended from KOMPOSOS-V cog/engine.py check_coherence, reduced to the
(subject, relation) grouping this layer actually needs.
"""

from __future__ import annotations

from .claims import Claim

# Relative tolerance for numeric objects (GRAMMAR.md section 8).
NUMERIC_TOLERANCE = 0.05


def _as_number(s: str) -> float | None:
    try:
        return float(str(s).strip().replace(",", ""))
    except ValueError:
        return None


def values_agree(a: str, b: str, tolerance: float = NUMERIC_TOLERANCE) -> bool:
    """Deterministic object comparison, shared with the judge's REJECT rule."""
    na, nb = _as_number(a), _as_number(b)
    if na is not None and nb is not None:
        scale = max(abs(na), abs(nb))
        if scale == 0.0:
            return True
        return abs(na - nb) / scale <= tolerance
    return str(a).strip().lower() == str(b).strip().lower()


def check(claims: list[Claim], ledger=None) -> list[dict]:
    """Return coherence violations; if a ledger is given, record a flag for each.

    Only claims with a full (subject, relation, obj) triple participate — free-text
    claims have nothing mechanically comparable yet (extraction is Phase 2).
    """
    groups: dict[tuple[str, str], list[Claim]] = {}
    for c in claims:
        if c.subject is None or c.relation is None or c.obj is None:
            continue
        key = (c.subject.strip().lower(), c.relation.strip().lower())
        groups.setdefault(key, []).append(c)

    violations: list[dict] = []
    for (subject, relation), members in groups.items():
        for i, a in enumerate(members):
            for b in members[i + 1:]:
                if not values_agree(a.obj, b.obj):
                    violation = {
                        "claim_ids": [a.id, b.id],
                        "subject": subject,
                        "relation": relation,
                        "reason": (f"objects disagree beyond tolerance: "
                                   f"{a.obj!r} ({a.speaker}) vs {b.obj!r} ({b.speaker})"),
                    }
                    violations.append(violation)
                    if ledger is not None:
                        ledger.record_flag(violation["claim_ids"], subject, relation,
                                           violation["reason"])
    return violations
