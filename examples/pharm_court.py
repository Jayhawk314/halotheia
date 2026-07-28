# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""Drug-repurposing hypotheses on trial — the coherence court over a REAL,
PMID-grounded pharma knowledge graph.

This is Chapter 4's structural/logical coherence pointed at a real domain. The
graph is 16 verified edges lifted from KOMPOSOS-IV-PHARM's
``action_verified_provenance.json`` (each edge carries a PubMed ID). Each claim —
"drug X treats disease Z" — is judged against that graph, and the court sorts
three epistemic situations exactly as the manual's ethic demands:

  * a **known indication** with direct therapeutic evidence  -> ACCEPT
  * a **repurposing hypothesis** with only a mechanistic chain -> QUARANTINE
    (plausible, unproven; a human should look)
  * an **unsupported claim** with no mechanism at all          -> QUARANTINE
    (and with an even fainter signal in the receipts)

The point is that the court will NOT certify a plausible-but-unproven repurposing
as verified. Nothing is fabricated: the drugs, targets, diseases, and edges are
all real.

The instructive case is a genuine repurposing story: **Metformin** (a diabetes
drug) against **Pancreatic Cancer**. A real mechanistic chain exists —
``Metformin --indirect_inhibitor--> AKT1 --associated_with--> Pancreatic_Cancer`` —
but there is no direct therapeutic edge, so the court quarantines it rather than
accepting. The mechanistic chain still leaves a faint positive trace in the
receipts (COG confidence above zero, higher categorical overlap) that separates
"worth a look" from the no-mechanism Melanoma claim.

Run it:

    python -m examples.pharm_court

Requires the vendored KOMPOSOS engines (cog, zfc) and pronoia + aletheia, all
in-repo. The verified edges live in ``examples/pharm_verified_edges.json``.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
for _sub in ("", "KOMPOSOS-V-base", "operadum", "aletheia"):
    _path = str(ROOT / _sub) if _sub else str(ROOT)
    if _path not in sys.path:
        sys.path.insert(0, _path)

EDGES_FILE = ROOT / "examples" / "pharm_verified_edges.json"


def build_pharm_graph():
    """Load the real verified edges into one shared Category."""
    from core.category import Category

    data = json.loads(EDGES_FILE.read_text())
    cat = Category(db_path=":memory:")
    for edge in data["edges"]:
        # Confidence 0.9: these are adjudicated, PMID-grounded edges.
        cat.connect(edge["source"], edge["target"], name=edge["relation"], confidence=0.9)
    return cat, data["edges"]


def build_lab(cat, *, ledger_path: str):
    """Wire the real engines into the court (same sockets as komposos_court)."""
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
                source=env.subject, target=env.obj, relation=env.relation, confidence=0.8
            ),
        ),
        DualZfcCategoryGate(dual_bridge),
    ]
    ledger = Ledger(ledger_path)
    audit = AletheiaAuditSink(
        ledger, evidence_type=Evidence, new_claim=new_claim, judge_and_record=judge_and_record
    )
    return WiringLab(gates, audit=audit), ledger


def _graph_evidence(edges) -> str:
    """The committed knowledge, serialized as the honesty vocabulary."""
    return "\n".join(f"{e['source']} {e['relation']} {e['target']}" for e in edges)


def judge_repurposing(cat, edges, lab, drug: str, disease: str):
    """Send 'drug treats disease' through the council wiring as a high-risk claim."""
    from halotheia import ClaimEnvelope, CouncilWiring, EvidenceRef

    text = f"{drug} treats {disease}"
    claim = ClaimEnvelope.create(
        text=text,
        subject=drug,
        relation="treats",
        obj=disease,
        evidence=(EvidenceRef.from_content("graph", "pharm-kg", _graph_evidence(edges)),),
        risk=0.9,  # convene the COG + ZFC/CAT reasoning bench
    )
    return lab.evaluate(claim, CouncilWiring())


def main() -> None:
    cat, edges = build_pharm_graph()
    cases = [
        ("Metformin", "Pancreatic_Cancer", "repurposing hypothesis with a real mechanistic spine"),
        ("Afatinib", "NSCLC", "a known indication (direct treats edge exists)"),
        ("Metformin", "Melanoma", "no mechanistic path from Metformin to Melanoma"),
    ]
    print(f"pharma knowledge graph: {len(edges)} verified PMID-grounded edges\n")
    with TemporaryDirectory() as tmp:
        lab, ledger = build_lab(cat, ledger_path=f"{tmp}/aletheia.jsonl")
        for drug, disease, note in cases:
            ev = judge_repurposing(cat, edges, lab, drug, disease)
            print(f"{drug} treats {disease}  ->  {ev.decision.state.value.upper()}")
            print(f"   ({note})")
            for r in ev.decision.receipts:
                print(f"     {r.engine:<18} {r.stance.value:<11} {r.native_verdict:<18} conf={r.confidence:.2f}")
            print()
        print(f"aletheia ledger committed (accepted repurposings): {len(ledger.committed())}")


if __name__ == "__main__":
    main()
