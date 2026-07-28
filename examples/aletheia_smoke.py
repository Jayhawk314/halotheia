# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""Exercise the real PRONOIA honesty function and Aletheia ledger adapter."""

from __future__ import annotations

from tempfile import TemporaryDirectory

from aletheia import Evidence, Ledger, judge_and_record, new_claim
from pronoia.honest_rank import grounding_of

from halotheia import Capability, ClaimEnvelope, CouncilWiring, EvidenceRef, WiringLab
from halotheia.audit import AletheiaAuditSink
from halotheia.contracts import Stance
from halotheia.gates import CallableGate, EvidenceGroundingGate, GateObservation, PronoiaHonestyGate


with TemporaryDirectory() as temporary:
    ledger = Ledger(f"{temporary}/aletheia.jsonl")
    audit = AletheiaAuditSink(
        ledger,
        evidence_type=Evidence,
        new_claim=new_claim,
        judge_and_record=judge_and_record,
    )
    lab = WiringLab(
        [
            EvidenceGroundingGate(),
            PronoiaHonestyGate(grounding_of),
            CallableGate(
                "category",
                Capability.STRUCTURE,
                lambda claim: GateObservation(Stance.SUPPORT, "PATH_FOUND", 0.9),
            ),
        ],
        audit=audit,
    )
    text = "A relates_to C"
    claim = ClaimEnvelope.create(
        text=text,
        subject="A",
        relation="relates_to",
        obj="C",
        evidence=(EvidenceRef.from_content("file", "graph", text),),
    )
    evaluation = lab.evaluate(claim, CouncilWiring())
    print(evaluation.decision.state.value, len(ledger.committed()))
