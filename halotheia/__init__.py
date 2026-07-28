# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""Halotheia: an experimental constitution for heterogeneous reasoning engines.

The package deliberately owns orchestration semantics, not engine internals.
KOMPOSOS, OPERADUM, PRONOIA, COG, Aletheia, and future engines remain peers
behind small adapters.
"""

from .contracts import (
    Capability,
    ClaimEnvelope,
    Decision,
    DecisionState,
    EngineReceipt,
    EvidenceRef,
    GateRole,
    ReceiptStatus,
    Stance,
)
from .lab import Evaluation, WiringLab
from .policy import ConstitutionalPolicy
from .wirings import AdaptiveWiring, AdversarialWiring, CouncilWiring, SequentialWiring

__all__ = [
    "AdaptiveWiring",
    "AdversarialWiring",
    "Capability",
    "ClaimEnvelope",
    "ConstitutionalPolicy",
    "CouncilWiring",
    "Decision",
    "DecisionState",
    "EngineReceipt",
    "Evaluation",
    "EvidenceRef",
    "GateRole",
    "ReceiptStatus",
    "SequentialWiring",
    "Stance",
    "WiringLab",
]

