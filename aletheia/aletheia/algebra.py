# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""The confidence algebra: a quantale with an annihilator (GRAMMAR.md section 7).

Confidence composes multiplicatively (it can only decay); status composes by minimum
over assertion premises; HOLLOW/ORPHAN/NOT_ASSESSED/REJECT premises annihilate the
composite's confidence to 0 and survive composition at any depth — vetoes are never
averaged away. (MOF pore-veto lesson, KOMPOSOS-IV-CHEM.)

A composition result is a rendering with a receipt, NOT a verdict: to commit a derived
conclusion, judge it like any claim, with committed_claim evidence for its premises.
"""

from __future__ import annotations

from dataclasses import dataclass

from .claims import Claim, PREMISE_KINDS
from .judge import AGREE, HOLLOW, NOT_ASSESSED, ORPHAN, REJECT, Verdict

# Strong -> weak (GRAMMAR.md section 7). min() over premises under this order.
STRENGTH = {AGREE: 4, HOLLOW: 3, ORPHAN: 2, NOT_ASSESSED: 1, REJECT: 0}
ANNIHILATORS = frozenset({HOLLOW, ORPHAN, NOT_ASSESSED, REJECT})


@dataclass(frozen=True)
class Composition:
    """A composed conclusion: derived status + decayed confidence + its receipt."""
    status: str
    confidence: float
    tier: str
    conclusion_text: str
    premise_ids: tuple[str, ...]
    weakest_ids: tuple[str, ...]        # the premise(s) that set the composite status
    assumption_ids: tuple[str, ...]     # declared premises the conclusion is conditional on
    receipt: tuple[dict, ...]           # one entry per premise: id, kind, status, confidence

    def plain(self) -> str:
        head = {
            AGREE: f"Derived — holds at confidence {self.confidence:.2f} "
                   f"(product of {len(self.premise_ids)} premise stake(s)).",
            HOLLOW: "Hollow — a load-bearing premise was never actually checked; "
                    "this conclusion has no receipt behind it.",
            ORPHAN: "Ungrounded — built on a premise with no evidence and no connection "
                    "to anything established.",
            NOT_ASSESSED: "Not assessed — depends on something that was never opened "
                          "or run in this session.",
            REJECT: "Contradicted — a premise conflicts with committed memory.",
        }[self.status]
        if self.status in ANNIHILATORS:
            head += f" Confidence: 0. Weakest premise(s): {', '.join(self.weakest_ids)}."
        if self.assumption_ids:
            head += f" Conditional on {len(self.assumption_ids)} assumption(s)."
        return head


def compose(premises: list,
            conclusion_text: str = "") -> Composition:
    """Compose premises into a conclusion.

    Each premise is either a (Claim, Verdict-or-None) pair — assertions must arrive
    with their Verdict; assumptions/constraints with None — or a prior Composition,
    which nests: its status and (already-decayed) confidence carry in unchanged, so
    an annihilator buried at any depth still absorbs.
    """
    if not premises:
        raise ValueError("nothing to compose")

    receipt: list[dict] = []
    assertion_statuses: list[tuple[str, str]] = []  # (claim/composite id, status)
    assumption_ids: list[str] = []
    premise_ids: list[str] = []
    confidence = 1.0

    for item in premises:
        if isinstance(item, Composition):
            cid = f"(composite of {', '.join(item.premise_ids)})"
            assertion_statuses.append((cid, item.status))
            receipt.append({"id": cid, "kind": "composition", "status": item.status,
                            "confidence": item.confidence})
            premise_ids.append(cid)
            confidence *= item.confidence
            continue
        claim, verdict = item
        premise_ids.append(claim.id)
        if claim.kind not in PREMISE_KINDS:
            raise ValueError(
                f"{claim.kind!r} can never be a premise (claim {claim.id}); "
                "this is an error, not a 0"
            )
        if claim.kind == "assertion":
            if verdict is None:
                raise ValueError(f"assertion {claim.id} has no verdict; judge it first")
            if verdict.claim_id != claim.id:
                raise ValueError(f"verdict {verdict.id} is not for claim {claim.id}")
            assertion_statuses.append((claim.id, verdict.status))
            receipt.append({"id": claim.id, "kind": claim.kind, "status": verdict.status,
                            "confidence": claim.confidence_value, "rule": verdict.rule})
        else:  # assumption / constraint: decays confidence, marks conditionality,
            #    and can never raise standing.
            assumption_ids.append(claim.id)
            receipt.append({"id": claim.id, "kind": claim.kind, "status": "declared",
                            "confidence": claim.confidence_value})
        confidence *= claim.confidence_value

    if assertion_statuses:
        weakest_rank = min(STRENGTH[s] for _, s in assertion_statuses)
        status = next(s for s in STRENGTH if STRENGTH[s] == weakest_rank)
        weakest_ids = tuple(cid for cid, s in assertion_statuses
                            if STRENGTH[s] == weakest_rank)
    else:
        # Built ONLY on assumptions: fluent, connected, receipt-free -> HOLLOW.
        status, weakest_ids = HOLLOW, tuple(assumption_ids)

    if status in ANNIHILATORS:
        confidence = 0.0  # the annihilator: vetoes survive, nothing averages them away

    return Composition(
        status=status,
        confidence=round(confidence, 6),
        tier="derived" if status == AGREE else
             ("not_assessed" if status == NOT_ASSESSED else "unjudged"),
        conclusion_text=conclusion_text,
        premise_ids=tuple(premise_ids),
        weakest_ids=weakest_ids,
        assumption_ids=tuple(assumption_ids),
        receipt=tuple(receipt),
    )
