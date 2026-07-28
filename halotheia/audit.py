# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""Audit sinks, including a narrow adapter for Aletheia's public API."""

from __future__ import annotations

from dataclasses import asdict
from typing import Any, Protocol

from .contracts import Decision, DecisionState, ReceiptStatus, Stance


class AuditSink(Protocol):
    def record(self, decision: Decision) -> None: ...


class NullAuditSink:
    def record(self, decision: Decision) -> None:
        return None


class InMemoryAuditSink:
    def __init__(self) -> None:
        self.decisions: list[Decision] = []

    def record(self, decision: Decision) -> None:
        self.decisions.append(decision)


class AletheiaAuditSink:
    """Notarize receipts and commit only Halotheia ACCEPT decisions.

    Constructors are injected to avoid adding filesystem paths or coupling the
    kernel to a particular Aletheia checkout.
    """

    def __init__(
        self,
        ledger: Any,
        *,
        evidence_type: Any,
        new_claim: Any,
        judge_and_record: Any,
    ) -> None:
        self.ledger = ledger
        self.evidence_type = evidence_type
        self.new_claim = new_claim
        self.judge_and_record = judge_and_record

    def record(self, decision: Decision) -> None:
        locators: dict[str, str] = {}
        for receipt in decision.receipts:
            locator = f"halotheia:{decision.claim.id}:{receipt.id}"
            self.ledger.record_access(
                "tool_call",
                locator,
                receipt.output_hash,
                meta={
                    "engine": receipt.engine,
                    "capability": receipt.capability.value,
                    "status": receipt.status.value,
                    "stance": receipt.stance.value,
                    "native_verdict": receipt.native_verdict,
                },
            )
            locators[receipt.id] = locator

        if decision.state != DecisionState.ACCEPT:
            return

        supporting = [
            receipt
            for receipt in decision.receipts
            if receipt.status == ReceiptStatus.RAN and receipt.stance == Stance.SUPPORT
        ]
        evidence = tuple(
            self.evidence_type("tool_call", locators[receipt.id], receipt.output_hash)
            for receipt in supporting
        )
        claim = self.new_claim(
            speaker="model",
            text=decision.claim.text,
            subject=decision.claim.subject,
            relation=decision.claim.relation,
            obj=decision.claim.obj,
            confidence_value=decision.claim.confidence,
            evidence=evidence,
        )
        self.ledger.record_claim(claim)
        verdict = self.judge_and_record(claim, self.ledger)
        if verdict.status != "agree":
            raise RuntimeError(f"Aletheia refused accepted claim: {verdict.status}")
        self.ledger.commit(claim.id)

