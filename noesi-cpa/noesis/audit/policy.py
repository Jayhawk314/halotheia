# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""policy — code-policy seam adapters for the ACL sample corpus.

Two mirror-image checks against an authoritative code reference *supplied by the
archive*, so a match/miss is an exact policy exception — not a guessed outlier:

* **Denylist (Cypress PCards).** A purchasing-card transaction whose merchant
  category code is on the prohibited-merchant list is a **CLASH** between the
  transaction and card policy.
* **Allowlist (Metaphor).** A sales transaction whose product code is absent
  from the inventory catalog is an **ORPHAN** — the line references a code with
  no counterpart in the authoritative master.

The matching cores (:func:`merchant_policy_verdicts`,
:func:`product_code_verdicts`) are pure functions over already-read records, so
they are unit-tested without the corpus. The ``cypress_*`` / ``metaphor_*``
loaders read the real ``.ACL`` project tables and feed them in. Every finding is
a canonical :class:`~noesis.seam.verdict.SeamVerdict`.
"""

from __future__ import annotations

import math

from noesis.audit.acl import read_project_table
from noesis.seam.verdict import SeamVerdict


def _score(x: object) -> float | None:
    if isinstance(x, bool) or not isinstance(x, (int, float)):
        return None
    return round(abs(x), 2) if math.isfinite(x) else None


# -- pure matching cores ------------------------------------------------------

def merchant_policy_verdicts(
    records: list[dict],
    prohibited: dict[str, str],
    *,
    code_field: str = "MerchCode",
    domain: str = "acl_pcard",
) -> list[SeamVerdict]:
    """CLASH for each transaction whose ``code_field`` is on the prohibited list."""
    out: list[SeamVerdict] = []
    for r in records:
        code = r.get(code_field)
        if code is None or code not in prohibited:
            continue
        out.append(SeamVerdict(
            domain=domain,
            key=(r.get("AccountNumber") or "", r.get("ReferenceNumber") or "", code),
            verdict="CLASH",
            policy="cypress.prohibited_merchant_v1",
            sources=("pcard_transaction", "card_policy"),
            score=_score(r.get("Amount")),
            reason=f"card used at prohibited merchant category {code} "
                   f"({prohibited[code]})",
            evidence={
                "merchant_code": code,
                "merchant_type": prohibited[code],
                "vendor": r.get("VendorName"),
                "amount": r.get("Amount"),
                "trans_date": str(r.get("TransDate")),
                "description": r.get("Description"),
                "parameters": {
                    "mode": "denylist", "code_field": code_field,
                    "policy_codes": len(prohibited),
                },
            },
        ))
    return out


def product_code_verdicts(
    records: list[dict],
    valid_codes: set[str],
    *,
    code_field: str = "Product_Number",
    domain: str = "acl_metaphor",
) -> list[SeamVerdict]:
    """ORPHAN for each transaction whose ``code_field`` is not in the catalog."""
    out: list[SeamVerdict] = []
    for r in records:
        code = r.get(code_field)
        if code is None or code in valid_codes:
            continue
        out.append(SeamVerdict(
            domain=domain,
            key=(r.get("Invoice") or "", code),
            verdict="ORPHAN",
            policy="metaphor.product_catalog_v1",
            sources=("transaction",),
            score=_score(r.get("Amount")),
            reason=f"product {code} is not in the inventory catalog "
                   "(invalid/unacceptable product code)",
            evidence={
                "product_number": code,
                "product_class": r.get("Product_Class"),
                "invoice": r.get("Invoice"),
                "amount": r.get("Amount"),
                "trans_date": str(r.get("Trans_Date")),
                "parameters": {
                    "mode": "allowlist", "code_field": code_field,
                    "catalog_codes": len(valid_codes),
                },
            },
        ))
    return out


# -- corpus loaders -----------------------------------------------------------

def cypress_prohibited_merchants(
    acl_path: str,
    *,
    transactions: str = "PcardTransactions",
    policy_table: str = "ProhibitedMerchantCodes",
) -> dict:
    """Read Cypress PCard tables and flag prohibited-merchant transactions."""
    prohibited = {
        r["MerchantCode"]: r["MerchantType"]
        for r in read_project_table(acl_path, policy_table).records
        if r.get("MerchantCode")
    }
    tx = read_project_table(acl_path, transactions)
    findings = merchant_policy_verdicts(list(tx.records), prohibited)
    return {
        "transactions": len(tx.records),
        "policy_codes": len(prohibited),
        "findings": findings,
        "amount_at_prohibited": round(
            sum(v.score for v in findings if v.score is not None), 2),
        "coverage": tx.coverage,
    }


def metaphor_invalid_product_codes(
    acl_path: str,
    *,
    transactions: str = "Metaphor_Trans_2018",
    catalog: str = "Metaphor_Inventory_2018",
    code_field: str = "Product_Number",
) -> dict:
    """Read Metaphor tables and flag transactions citing non-catalog products."""
    valid = {
        r.get(code_field)
        for r in read_project_table(acl_path, catalog).records
        if r.get(code_field)
    }
    tx = read_project_table(acl_path, transactions)
    findings = product_code_verdicts(list(tx.records), valid, code_field=code_field)
    return {
        "transactions": len(tx.records),
        "catalog_codes": len(valid),
        "findings": findings,
        "coverage": tx.coverage,
    }
