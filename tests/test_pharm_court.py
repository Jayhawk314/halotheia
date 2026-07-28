# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""Drug-repurposing coherence on a real verified pharma graph.

Skips unless the vendored KOMPOSOS engines, pronoia, and aletheia all import.
Asserts the three-way epistemic sort: known indication accepts; a repurposing
hypothesis and an unsupported claim both quarantine, but the one with a real
mechanistic chain leaves a stronger COG trace than the one without.
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
for _sub in ("", "KOMPOSOS-V-base", "operadum", "aletheia"):
    _path = str(ROOT / _sub) if _sub else str(ROOT)
    if _path not in sys.path:
        sys.path.insert(0, _path)

pytest.importorskip("cog.engine", reason="needs the vendored KOMPOSOS-V-base engines")
pytest.importorskip("zfc.bridge", reason="needs the vendored KOMPOSOS-V-base engines")
pytest.importorskip("pronoia.honest_rank", reason="install operadum: pip install -e ./operadum")
pytest.importorskip("aletheia", reason="needs the vendored aletheia ledger")

# Load the example by path: operadum ships its own examples/ package (see
# test_komposos_court) so a bare import would bind to the wrong tree.
_spec = importlib.util.spec_from_file_location(
    "pharm_court_example", ROOT / "examples" / "pharm_court.py"
)
_ex = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_ex)

from halotheia.contracts import DecisionState  # noqa: E402


def _cog_conf(decision):
    return next(r.confidence for r in decision.receipts if r.engine == "cog")


def test_repurposing_court_sorts_three_epistemic_situations(tmp_path):
    cat, edges = _ex.build_pharm_graph()
    lab, ledger = _ex.build_lab(cat, ledger_path=str(tmp_path / "aletheia.jsonl"))

    known = _ex.judge_repurposing(cat, edges, lab, "Afatinib", "NSCLC").decision
    hypothesis = _ex.judge_repurposing(cat, edges, lab, "Metformin", "Pancreatic_Cancer").decision
    unsupported = _ex.judge_repurposing(cat, edges, lab, "Metformin", "Melanoma").decision

    # Known indication (direct therapeutic evidence) is certified.
    assert known.state == DecisionState.ACCEPT
    assert next(r.native_verdict for r in known.receipts if r.engine == "cog") == "AGREE"

    # A plausible-but-unproven repurposing is NOT certified — it is held for review.
    assert hypothesis.state == DecisionState.QUARANTINE
    # Neither is a claim with no mechanism.
    assert unsupported.state == DecisionState.QUARANTINE

    # The mechanistic chain leaves a stronger COG trace than the no-mechanism claim.
    assert _cog_conf(hypothesis) > _cog_conf(unsupported)

    # Exactly the one known indication reached the ledger.
    assert len(ledger.committed()) == 1
