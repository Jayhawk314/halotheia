# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""score — grade findings against locked ground truth, in counts and dollars.

Precision/recall on the *findings* (did we flag the real leaks and only those),
plus the number that matters in AP recovery: dollars correctly identified.
"""

from __future__ import annotations

from noesis.ap.model import Finding


def score(found: list[Finding], truth: set, injected: list[Finding]) -> dict:
    found_keys = {f.key for f in found}
    tp_keys = found_keys & truth
    precision = len(tp_keys) / len(found_keys) if found_keys else 1.0
    recall = len(tp_keys) / len(truth) if truth else 1.0
    f1 = 2 * precision * recall / (precision + recall) if (precision + recall) else 0.0

    # Dollars: credit recovery only for findings that are genuinely true, valued at
    # the injected amount at risk (we never take dollar credit for a false positive).
    risk_by_key = {f.key: f.amount_at_risk for f in injected}
    dollars_found = round(sum(risk_by_key.get(k, 0.0) for k in tp_keys), 2)
    dollars_total = round(sum(f.amount_at_risk for f in injected), 2)
    return {
        "precision": precision,
        "recall": recall,
        "f1": f1,
        "flagged": len(found_keys),
        "true_positives": len(tp_keys),
        "dollars_found": dollars_found,
        "dollars_total": dollars_total,
    }


def by_kind(found: list[Finding], truth: set) -> dict:
    kinds = sorted({k[0] for k in truth})
    out = {}
    found_keys = {f.key for f in found}
    for kind in kinds:
        t = {k for k in truth if k[0] == kind}
        f = {k for k in found_keys if k[0] == kind}
        tp = len(t & f)
        out[kind] = {
            "recall": tp / len(t) if t else 1.0,
            "precision": tp / len(f) if f else 1.0,
            "found": tp,
            "truth": len(t),
        }
    return out
