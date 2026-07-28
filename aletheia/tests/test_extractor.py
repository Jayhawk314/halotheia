# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""Extractor v1: proposals are proposals, not claims (GRAMMAR.md section 10; law 1)."""

import tempfile
import unittest
from pathlib import Path

from aletheia import NOT_ASSESSED, Ledger, judge
from aletheia.extractor import extract, to_claim


class TestExtract(unittest.TestCase):
    def test_finds_paths_and_urls(self):
        text = ("I reviewed core/config.py and the docs at https://example.com/spec "
                "and also core/config.py again.")
        proposals = extract(text)
        self.assertEqual([p.locator for p in proposals],
                         ["core/config.py", "https://example.com/spec"])  # deduped
        self.assertEqual({p.relation for p in proposals}, {"refers_to"})

    def test_plain_text_yields_nothing(self):
        self.assertEqual(extract("the moon is made of cheese"), [])

    def test_proposal_carries_context_not_verdict(self):
        p = extract("as shown in utils/helpers.py the fix works")[0]
        self.assertIn("utils/helpers.py", p.context)
        self.assertFalse(hasattr(p, "status"))  # no standing of any kind

    def test_extracted_claim_still_faces_the_judge(self):
        # Extraction buys nothing at the gate: an extracted file reference with no
        # access event is not_assessed, same as a hand-entered one.
        with tempfile.TemporaryDirectory() as tmp:
            ledger = Ledger(Path(tmp) / "session.jsonl")
            proposal = extract("I checked unread/module.py carefully")[0]
            claim = to_claim(proposal, speaker="model")
            ledger.record_claim(claim)
            self.assertEqual(judge(claim, ledger).status, NOT_ASSESSED)


if __name__ == "__main__":
    unittest.main()
