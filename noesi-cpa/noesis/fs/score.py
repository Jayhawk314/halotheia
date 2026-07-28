# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""score — grade the forensic flags against known fraud/clean labels.

A labeled panel is firms whose outcome is known (SEC-charged fraud vs clean peer).
We report how well the M-score's flag matches the label — honestly including the
firms it can't score (refusals), which are neither credited nor penalized.
"""

from __future__ import annotations


def score_panel(rows: list[dict]) -> dict:
    """rows: {name, label ('fraud'|'clean'), m (float|None), flagged (bool|None)}."""
    scored = [r for r in rows if r.get("m") is not None]
    refused = [r for r in rows if r.get("m") is None]
    tp = sum(1 for r in scored if r["label"] == "fraud" and r["flagged"])
    fn = sum(1 for r in scored if r["label"] == "fraud" and not r["flagged"])
    fp = sum(1 for r in scored if r["label"] == "clean" and r["flagged"])
    tn = sum(1 for r in scored if r["label"] == "clean" and not r["flagged"])
    frauds = tp + fn
    cleans = fp + tn
    return {
        "n": len(rows),
        "scored": len(scored),
        "refused": len(refused),
        "tp": tp, "fn": fn, "fp": fp, "tn": tn,
        "recall": tp / frauds if frauds else None,        # frauds caught
        "specificity": tn / cleans if cleans else None,   # clean firms left alone
        "precision": tp / (tp + fp) if (tp + fp) else None,
    }
