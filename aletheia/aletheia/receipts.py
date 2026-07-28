# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""Receipts: the openable record behind every verdict. GRAMMAR.md section 9.

Field list ported from KOMPOSOS-V-base/core/loop.py (FillResult) and the noesis memory
plugin's per-claim report: every gate's output, structured, nothing summarized away.
A receipt is built entirely from ledger events — it can be rebuilt by anyone who holds
the ledger file, which is the point: checkable without trusting the system.

Plain language leads; the structured dict rides alongside (design law 7).
"""

from __future__ import annotations

from .claims import Claim


def build(claim_id: str, ledger) -> dict:
    """Assemble the full receipt for one claim from the session ledger.

    Carries structured subject/relation/object (the P0 known limit: plain() leaned on
    the reason string; downstream renderers should use these fields, not parse prose).
    """
    claim: Claim | None = ledger.claims().get(claim_id)
    if claim is None:
        return {"error": f"no claim {claim_id!r} in this session", "claim_id": claim_id}
    verdict = ledger.verdict_for(claim_id)
    receipt = {
        "claim_id": claim.id,
        "speaker": claim.speaker,
        "kind": claim.kind,
        "text": claim.text,
        "subject": claim.subject,
        "relation": claim.relation,
        "object": claim.obj,
        "confidence_word": claim.confidence_word,
        "confidence_value": claim.confidence_value,
        "parents": list(claim.parents),
        "evidence_offered": [e.to_dict() for e in claim.evidence],
        "judged": verdict is not None,
        "committed": claim_id in ledger.committed(),
        "expired": ledger.is_expired(claim_id),
    }
    if verdict is not None:
        receipt.update({
            "status": verdict["status"],
            "rule": verdict["rule"],
            "reason": verdict["reason"],
            "verdict_id": verdict["id"],
            "verdict_ts": verdict["ts"],
            "checked": list(verdict["checked"]),
        })
    return receipt


def plain(receipt: dict) -> str:
    """One paragraph a person can read; every sentence backed by a receipt field."""
    if "error" in receipt:
        return receipt["error"]
    who = "The model" if receipt["speaker"] == "model" else "The user"
    lines = [f"{who} said ({receipt['kind']}): \"{receipt['text']}\""]
    if receipt["subject"] is not None and receipt["relation"] is not None:
        lines.append(f"About: {receipt['subject']} — {receipt['relation']} — "
                     f"{receipt['object']}.")
    lines.append(f"Stated confidence: {receipt['confidence_word']} "
                 f"({receipt['confidence_value']:.2f}).")
    if not receipt["judged"]:
        state = "expired unjudged" if receipt["expired"] else "not judged yet"
        lines.append(f"Standing: {state} — this claim proves nothing and commits nothing.")
        return "\n".join(lines)
    n_res = sum(1 for c in receipt["checked"] if c.get("resolved"))
    lines.append(f"Verdict: {receipt['status'].upper()} (rule: {receipt['rule']}) — "
                 f"{receipt['reason']}.")
    for c in receipt["checked"]:
        mark = "resolved" if c.get("resolved") else "FAILED"
        lines.append(f"  evidence {c['kind']} '{c['locator']}': {mark} — {c['why']}")
    if not receipt["checked"]:
        lines.append("  no evidence was offered.")
    else:
        lines.append(f"  {n_res} of {len(receipt['checked'])} pointer(s) resolved.")
    lines.append("Committed to session memory." if receipt["committed"]
                 else "Not in committed memory.")
    return "\n".join(lines)
