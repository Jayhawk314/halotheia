# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""Durable hosting for independently implemented CLASH monitors.

The shared layer is intentionally narrow: source lifecycle, refusal, canonical
verdicts, deduplication, and receipts are fixed. The meaning of agreement is a
swappable domain policy. GRID keeps its relative-discrepancy checker, SEC keeps
its structured Gray-modification checker, and CHEM keeps separate native
material-interface and strategy-coherence decisions. SILICON keeps native
multi-view fidelity, double-patterning, and semiconductor-interface policies.

``ClashChecker`` remains a useful scalar synthetic policy. The repository
bridge executes the real GRID, SEC, CHEM, and SILICON workflows in isolated
interpreters and normalizes only their outputs into ``SeamVerdict`` receipts.
"""

from noesis.seam.aligner import align
from noesis.seam.checker import ClashChecker, MergedChecker, score
from noesis.seam.model import Reading, SeamCase, Verdict
from noesis.seam.synthetic import generic_seam
from noesis.seam.verdict import SeamVerdict

__all__ = [
    "ClashChecker",
    "MergedChecker",
    "Reading",
    "SeamCase",
    "SeamVerdict",
    "Verdict",
    "align",
    "generic_seam",
    "score",
]
