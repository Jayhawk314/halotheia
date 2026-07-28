# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""Receipts (P1): structured fields + plain rendering, rebuilt from the ledger alone."""

import tempfile
import unittest
from pathlib import Path

from aletheia import receipts
from aletheia.claims import new_claim
from aletheia.evidence import Evidence, hash_content
from aletheia.judge import judge_and_record
from aletheia.ledger import Ledger


class Receipts(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.ledger = Ledger(Path(self.dir.name) / "session.jsonl")

    def tearDown(self):
        self.dir.cleanup()

    def test_judged_receipt_carries_structured_fields_and_checked_evidence(self):
        h = hash_content("the actual bytes")
        self.ledger.record_access("file", "core/config.py", content_hash=h)
        claim = new_claim("model", "config.py sets retries to 3",
                          subject="core/config.py", relation="sets_retries", obj="3",
                          evidence=(Evidence("file", "core/config.py", content_hash=h),))
        self.ledger.record_claim(claim)
        judge_and_record(claim, self.ledger)
        r = receipts.build(claim.id, self.ledger)
        self.assertEqual(r["status"], "agree")
        self.assertEqual((r["subject"], r["relation"], r["object"]),
                         ("core/config.py", "sets_retries", "3"))
        self.assertTrue(r["judged"])
        self.assertTrue(r["checked"][0]["resolved"])
        text = receipts.plain(r)
        self.assertIn("AGREE", text)
        self.assertIn("core/config.py", text)

    def test_unjudged_claim_receipt_says_it_proves_nothing(self):
        claim = new_claim("model", "something unexamined")
        self.ledger.record_claim(claim)
        r = receipts.build(claim.id, self.ledger)
        self.assertFalse(r["judged"])
        self.assertIn("proves nothing", receipts.plain(r))

    def test_missing_claim_is_an_error_not_a_fabricated_receipt(self):
        r = receipts.build("cl-nope", self.ledger)
        self.assertIn("error", r)


if __name__ == "__main__":
    unittest.main()
