# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""ap_bridge — run the standalone AP-recovery module inside the engagement.

The ``noesis.ap`` module already finds duplicate/split/overbill/unsupported
payments over a payment register. This adapter feeds it the engagement's
``ap_register`` subledger and maps its findings back into audit findings (cycle
"payables"), resolving each to a seeded misstatement id by the records it flagged.
Reusing the module unchanged is the point: a cycle detector can be a whole
existing engine, not just a function.
"""

from __future__ import annotations

from noesis.ap.checks import recover
from noesis.ap.model import Record


def ap_findings(subledgers: dict, *, threshold: float = 5000.0, po_required: float = 5000.0) -> list[dict]:
    reg = subledgers.get("ap_register", [])
    if not reg:
        return []
    ms_by_id = {r["id"]: r.get("_ms") for r in reg}
    records = [
        Record(id=r["id"], vendor=r["vendor"], invoice_no=r["invoice_no"], amount=r["amount"],
               day=r["day"], po_id=r.get("po_id"), po_amount=r.get("po_amount"),
               received=r.get("received", True))
        for r in reg
    ]
    out: list[dict] = []
    for f in recover(records, threshold=threshold, po_required=po_required):
        tags = {ms_by_id.get(i) for i in f.record_ids} - {None}
        mid = sorted(tags)[0] if tags else None   # None => a genuine false positive (penalized)
        out.append({
            "cycle": "payables", "account": "Accounts Payable",
            "amount": round(f.amount_at_risk, 2),
            "description": f"{f.kind.lower()}: {f.detail}",
            "misstatement_id": mid, "kind": "exception",
        })
    return out
