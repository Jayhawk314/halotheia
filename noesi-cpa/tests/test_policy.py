# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""Tests for the ACL code-policy adapters (Cypress denylist, Metaphor allowlist).

The matching cores are tested deterministically on synthetic records. Corpus
integration tests reproduce the real counts and are skipped when the gitignored
publisher archive is absent.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from noesis.audit.policy import (
    cypress_prohibited_merchants,
    merchant_policy_verdicts,
    metaphor_invalid_product_codes,
    product_code_verdicts,
)

_EXTRACT = Path("data/external/audit/acl_sample/extracted")
_CYPRESS = _EXTRACT / "ACL_Cypress_PCards/ACL_Cypress_PCards.ACL"
_METAPHOR = _EXTRACT / "Metaphor.ACL"


def test_merchant_denylist_flags_only_prohibited_codes() -> None:
    prohibited = {"5541": "Service Stations", "7995": "Gambling"}
    records = [
        {"AccountNumber": "A1", "ReferenceNumber": "R1", "MerchCode": "5541",
         "Amount": 31.50, "VendorName": "Gas Co", "Description": "fuel"},
        {"AccountNumber": "A1", "ReferenceNumber": "R2", "MerchCode": "5812",
         "Amount": 20.0, "VendorName": "Diner"},        # not prohibited
        {"AccountNumber": "A2", "ReferenceNumber": "R3", "MerchCode": "7995",
         "Amount": 100.0, "VendorName": "Casino"},
    ]
    v = merchant_policy_verdicts(records, prohibited)
    assert len(v) == 2
    assert {x.verdict for x in v} == {"CLASH"}
    assert v[0].sources == ("pcard_transaction", "card_policy")
    assert v[0].score == 31.50 and v[0].evidence["merchant_type"] == "Service Stations"
    # The governing policy parameters ride along in every receipt (step 5).
    assert v[0].evidence["parameters"] == {
        "mode": "denylist", "code_field": "MerchCode", "policy_codes": 2}
    assert all(len(x.receipt_id) == 64 for x in v)   # content-addressed receipts


def test_product_allowlist_flags_codes_not_in_catalog() -> None:
    valid = {"010102710", "030305601"}
    records = [
        {"Invoice": "1", "Product_Number": "010102710", "Amount": 10.0},   # valid
        {"Invoice": "2", "Product_Number": "030305603", "Amount": 42.36,
         "Product_Class": "03"},                                            # phantom
    ]
    v = product_code_verdicts(records, valid)
    assert len(v) == 1
    assert v[0].verdict == "ORPHAN" and v[0].sources == ("transaction",)
    assert v[0].evidence["product_number"] == "030305603"
    assert len(v[0].receipt_id) == 64


def test_negative_or_missing_amount_scores_none_not_error() -> None:
    v = merchant_policy_verdicts(
        [{"AccountNumber": "A", "ReferenceNumber": "R", "MerchCode": "X"}],
        {"X": "bad"},
    )
    assert v[0].score is None   # missing amount -> no score, still a valid verdict


@pytest.mark.skipif(not _CYPRESS.exists(), reason="ACL sample corpus not present")
def test_cypress_real_corpus_counts() -> None:
    r = cypress_prohibited_merchants(str(_CYPRESS))
    assert r["transactions"] == 33558
    assert len(r["findings"]) == 8
    assert r["amount_at_prohibited"] == 175.76
    assert all(v.verdict == "CLASH" and len(v.receipt_id) == 64 for v in r["findings"])


@pytest.mark.skipif(not _METAPHOR.exists(), reason="ACL sample corpus not present")
def test_metaphor_real_corpus_counts() -> None:
    r = metaphor_invalid_product_codes(str(_METAPHOR))
    assert r["transactions"] == 339
    assert len(r["findings"]) == 3
    assert {v.evidence["product_number"] for v in r["findings"]} == {"030305603"}
    assert all(v.verdict == "ORPHAN" and len(v.receipt_id) == 64 for v in r["findings"])


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-q"]))
