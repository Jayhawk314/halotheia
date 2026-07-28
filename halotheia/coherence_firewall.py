# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""The coherence firewall — where the math engines and the firewall become one.

The honesty-core firewall (``halotheia.firewall``) asks "did you observe this?".
This one asks the harder question the KOMPOSOS engines were built for: **does the
agent's belief cohere with a verified knowledge graph?** It routes the belief
through the real COG judge and the real ZFC/CAT dual engine (the same gates that
power the coherence court) and returns the firewall's verdict:

    both engines support the belief   -> AUTHORIZE
    unsupported / only partial        -> HOLD    (a human should look)
    contradicted                      -> BLOCK

This is the deterministic, non-LLM reasoning layer: COG finds a supporting path,
ZFC cross-checks it logically, CAT structurally. Heavier than the honesty core
(needs the vendored KOMPOSOS engines: cog, zfc), so it lives in its own module.
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

from .contracts import Capability, ClaimEnvelope, DecisionState
from .firewall import ActionOutcome
from .gates import CogGate, DualZfcCategoryGate
from .lab import WiringLab
from .policy import ConstitutionalPolicy
from .wirings import CouncilWiring

_OUTCOME = {
    DecisionState.ACCEPT: ActionOutcome.AUTHORIZE,
    DecisionState.QUARANTINE: ActionOutcome.HOLD,
    DecisionState.REJECT: ActionOutcome.BLOCK,
}


def _ensure_engines_on_path() -> None:
    """Put the vendored KOMPOSOS engine root on sys.path (cog / zfc / core).

    Deliberately NOT operadum: this firewall doesn't need it, and adding
    operadum's tree exposes its ``examples`` package, which would shadow the
    repo's ``examples`` for anything doing a bare ``import examples``.
    """
    root = Path(__file__).resolve().parents[1]
    p = str(root / "KOMPOSOS-V-base")
    if p not in sys.path:
        sys.path.insert(0, p)


class CoherenceFirewall:
    """Gate an agent belief on its coherence with a verified knowledge graph."""

    def __init__(self, category: Any) -> None:
        _ensure_engines_on_path()
        from cog.engine import CogEngine
        from cog.schema import CogClaim
        from cog.session import CogSession
        from zfc.bridge import DualEngineBridge
        from zfc.store_adapter import StoreAdapter

        self.category = category
        cog_engine = CogEngine(CogSession(category=category))
        dual_bridge = DualEngineBridge(StoreAdapter(category), category=category)

        self.lab = WiringLab(
            [
                CogGate(
                    cog_engine,
                    lambda env: CogClaim(
                        source=env.subject, target=env.obj,
                        relation=env.relation, confidence=0.8,
                    ),
                ),
                DualZfcCategoryGate(dual_bridge),
            ],
            # The coherence bench is the decider: a belief is authorized only when
            # COG (coherence) and ZFC (logic) both back it.
            policy=ConstitutionalPolicy(
                baseline=(Capability.COHERENCE, Capability.LOGIC), deep=()),
        )

    def evaluate(self, subject: str, relation: str, obj: str):
        """Full court evaluation of the belief `subject relation obj`."""
        claim = ClaimEnvelope.create(
            text=f"{subject} {relation} {obj}",
            subject=subject, relation=relation, obj=obj,
        )
        return self.lab.evaluate(claim, CouncilWiring())

    def judge(self, subject: str, relation: str, obj: str) -> ActionOutcome:
        """AUTHORIZE / HOLD / BLOCK the action behind the belief."""
        return _OUTCOME[self.evaluate(subject, relation, obj).decision.state]

    @staticmethod
    def verdicts(evaluation) -> dict[str, str]:
        return {r.engine: r.native_verdict for r in evaluation.decision.receipts}
