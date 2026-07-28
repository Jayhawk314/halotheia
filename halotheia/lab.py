# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""The experimental wiring laboratory."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, Mapping

from .audit import AuditSink, NullAuditSink
from .contracts import ClaimEnvelope, Decision
from .policy import ConstitutionalPolicy
from .wirings import Gate, Wiring


@dataclass(frozen=True)
class Evaluation:
    decision: Decision
    trace: tuple[str, ...]


class WiringLab:
    def __init__(
        self,
        gates: Iterable[Gate] = (),
        *,
        policy: ConstitutionalPolicy | None = None,
        audit: AuditSink | None = None,
    ) -> None:
        self._gates = list(gates)
        self.policy = policy or ConstitutionalPolicy()
        self.audit = audit or NullAuditSink()

    @property
    def gates(self) -> tuple[Gate, ...]:
        return tuple(self._gates)

    def register(self, gate: Gate) -> None:
        if any(existing.name == gate.name for existing in self._gates):
            raise ValueError(f"gate {gate.name!r} is already registered")
        self._gates.append(gate)

    def evaluate(self, claim: ClaimEnvelope, wiring: Wiring) -> Evaluation:
        required = self.policy.required_for(claim)
        relevant = [gate for gate in self._gates if gate.capabilities & required]
        run = wiring.run(claim, relevant, required)
        policy_result = self.policy.decide(required, run.receipts)
        decision = Decision(
            claim=claim,
            state=policy_result.state,
            wiring=run.name,
            required=required,
            receipts=run.receipts,
            reasons=policy_result.reasons,
            duration_ms=run.duration_ms,
        )
        self.audit.record(decision)
        return Evaluation(decision, run.trace)

    def compare(self, claim: ClaimEnvelope, wirings: Iterable[Wiring]) -> Mapping[str, Evaluation]:
        return {wiring.name: self.evaluate(claim, wiring) for wiring in wirings}

