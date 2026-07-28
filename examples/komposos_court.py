# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""The KOMPOSOS math engines standing trial in halotheia's court.

This is the end-to-end proof that the two systems unify with NO changes to the
court's adapters: the real COG judge and the real ZFC/CAT dual engine (both from
the vendored ``KOMPOSOS-V-base``) are plugged into the existing ``CogGate`` and
``DualZfcCategoryGate`` shells in ``halotheia.gates``, alongside the real PRONOIA
honesty function and a real Aletheia ledger. One claim flows through, all five
engines testify, and the constitutional policy accepts it.

Everything is loaded from inside the halotheia repo (see WHAT_CONNECTS_TO_WHAT.md).

Run it:

    python -m examples.komposos_court        # from the repo root
    python examples/komposos_court.py

Key gotcha reproduced here: the default ``ConstitutionalPolicy`` only demands the
cheap capabilities (grounding, honesty, structure). COG (COHERENCE) and ZFC
(LOGIC) join the court only when the claim is marked ``risk >= 0.7`` — so the
claim below sets ``risk=0.9`` to convene the full bench.
"""

from __future__ import annotations

import sys
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
# The four engine roots, all vendored in-repo. Each is added to sys.path so the
# scripts import the in-repo copy, never a sibling checkout out in github\.
for _sub in ("", "KOMPOSOS-V-base", "operadum", "aletheia"):
    _path = str(ROOT / _sub) if _sub else str(ROOT)
    if _path not in sys.path:
        sys.path.insert(0, _path)


def build_shared_graph():
    """One knowledge graph: A -r1-> B -r2-> C, plus the direct edge A -relates_to-> C.

    The 2-hop spine A->B->C gives COG a supporting path and the dual engine a
    real categorical witness for the claim "A relates_to C".
    """
    from core.category import Category

    cat = Category(db_path=":memory:")
    cat.connect("A", "B", name="r1", confidence=0.9)
    cat.connect("B", "C", name="r2", confidence=0.85)
    cat.connect("A", "C", name="relates_to", confidence=0.8)
    return cat


def build_lab(cat, *, ledger_path: str):
    """Wire the real engines into the court and return (lab, ledger).

    No court code is modified — every engine enters through an existing socket:
      COG        -> CogGate               (halotheia/gates.py:203)
      ZFC/CAT    -> DualZfcCategoryGate    (halotheia/gates.py:160)
      PRONOIA    -> PronoiaHonestyGate     (halotheia/gates.py:131)
      Aletheia   -> AletheiaAuditSink      (halotheia/audit.py:28)
    """
    from cog.engine import CogEngine
    from cog.schema import CogClaim
    from cog.session import CogSession
    from zfc.bridge import DualEngineBridge
    from zfc.store_adapter import StoreAdapter

    from pronoia.honest_rank import grounding_of

    from aletheia import Evidence, Ledger, judge_and_record, new_claim

    from halotheia import WiringLab
    from halotheia.audit import AletheiaAuditSink
    from halotheia.gates import (
        CogGate,
        DualZfcCategoryGate,
        EvidenceGroundingGate,
        PronoiaHonestyGate,
    )

    cog_engine = CogEngine(CogSession(category=cat))
    dual_bridge = DualEngineBridge(StoreAdapter(cat), category=cat)

    gates = [
        EvidenceGroundingGate(),
        PronoiaHonestyGate(grounding_of),
        CogGate(
            cog_engine,
            lambda env: CogClaim(
                source=env.subject,
                target=env.obj,
                relation=env.relation,
                confidence=0.8,
            ),
        ),
        DualZfcCategoryGate(dual_bridge),
    ]

    ledger = Ledger(ledger_path)
    audit = AletheiaAuditSink(
        ledger,
        evidence_type=Evidence,
        new_claim=new_claim,
        judge_and_record=judge_and_record,
    )
    return WiringLab(gates, audit=audit), ledger


def try_claim(cat, lab):
    """Send the high-risk claim 'A relates_to C' through the council wiring."""
    from halotheia import ClaimEnvelope, CouncilWiring, EvidenceRef

    text = "A relates_to C"
    claim = ClaimEnvelope.create(
        text=text,
        subject="A",
        relation="relates_to",
        obj="C",
        evidence=(EvidenceRef.from_content("file", "graph", text),),
        risk=0.9,  # >= deep_risk_threshold: convene COG (COHERENCE) + ZFC (LOGIC)
    )
    return lab.evaluate(claim, CouncilWiring())


def main() -> None:
    cat = build_shared_graph()
    with TemporaryDirectory() as tmp:
        lab, ledger = build_lab(cat, ledger_path=f"{tmp}/aletheia.jsonl")
        evaluation = try_claim(cat, lab)

        print(f"DECISION: {evaluation.decision.state.value}")
        print(f"aletheia ledger committed: {len(ledger.committed())}")
        print("receipts:")
        for r in evaluation.decision.receipts:
            print(
                f"  {r.engine:<20} {r.stance.value:<10} {r.native_verdict:<22} "
                f"conf={r.confidence:.2f}  {r.detail[:56]}"
            )


if __name__ == "__main__":
    main()
