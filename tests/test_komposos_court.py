# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""The unified-wiring proof, as a test.

Skips cleanly unless the vendored KOMPOSOS engines (cog, zfc), pronoia, and
aletheia are all importable — so CI without the engine trees stays green while a
full checkout proves the real bench.
"""

from __future__ import annotations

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

import importlib.util  # noqa: E402

# Load the example by file path: `operadum` (on sys.path above) ships its own
# `examples/` package, so a bare `import examples.komposos_court` would bind to
# the wrong tree. Loading by location avoids that name collision.
_spec = importlib.util.spec_from_file_location(
    "komposos_court_example", ROOT / "examples" / "komposos_court.py"
)
_example = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_example)
build_lab = _example.build_lab
build_shared_graph = _example.build_shared_graph
try_claim = _example.try_claim

from halotheia.contracts import Capability, DecisionState  # noqa: E402


def test_real_cog_and_zfc_engines_accept_a_grounded_claim(tmp_path):
    cat = build_shared_graph()
    lab, ledger = build_lab(cat, ledger_path=str(tmp_path / "aletheia.jsonl"))
    decision = try_claim(cat, lab).decision

    assert decision.state == DecisionState.ACCEPT
    assert len(ledger.committed()) == 1

    # All five engines must have testified: grounding, honesty, COG, ZFC, CAT.
    engines = {receipt.engine for receipt in decision.receipts}
    assert {"evidence_grounding", "pronoia_honesty", "cog", "zfc", "category"} <= engines

    # The high-risk claim convened the deep bench (COHERENCE + LOGIC).
    caps = {receipt.capability for receipt in decision.receipts}
    assert Capability.COHERENCE in caps
    assert Capability.LOGIC in caps

    cog = next(r for r in decision.receipts if r.engine == "cog")
    assert cog.native_verdict == "AGREE"
