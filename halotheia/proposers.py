# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""Proposal-only adapters. Their outputs still require independent judgment."""

from __future__ import annotations

from typing import Any

from .contracts import Capability, ClaimEnvelope, EvidenceRef


class OptimusGapProposer:
    def __init__(self, engine: Any, relation: str = "composes_to") -> None:
        self.engine = engine
        self.relation = relation

    def propose(self) -> tuple[ClaimEnvelope, ...]:
        claims = []
        for gap in self.engine.find_structural_gaps():
            source, target, via = gap["source"], gap["target"], gap["via"]
            claim_text = f"{source} {self.relation} {target} via {via}"
            evidence = EvidenceRef.from_content(
                "tool_call",
                f"optimus:gap:{source}:{via}:{target}",
                claim_text,
                {"path_confidence": gap["path_confidence"]},
            )
            claims.append(
                ClaimEnvelope.create(
                    text=claim_text,
                    subject=source,
                    relation=self.relation,
                    obj=target,
                    proposer="optimus",
                    confidence=gap["path_confidence"],
                    evidence=(evidence,),
                    requested=frozenset({Capability.COHERENCE}),
                    context={"via": via, "proposal_only": True},
                )
            )
        return tuple(claims)
