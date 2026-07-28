# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""THE soul test. Do not delete. Do not weaken.

On 2026-07-17, the frontier model working with James reviewed CHEM UI pages BY FILENAME,
without opening them, and wrapped the assessments in confident prose. James caught it by
hand. This layer exists so that catch happens by construction: a claim referencing a file
with no read/run event in the session ledger MUST render as not_assessed, and any
conclusion composed from it inherits that status.

If this test ever gets deleted or weakened, the project has lost its way.
"""

import tempfile
import unittest
from pathlib import Path

from aletheia import (
    AGREE, NOT_ASSESSED, Evidence, Ledger, compose, hash_content, judge,
    judge_and_record, new_claim,
)

PAGE = "chem_ui/pages/run_detail.py"


class OriginStory(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.ledger = Ledger(Path(self._tmp.name) / "session.jsonl")

    def tearDown(self):
        self._tmp.cleanup()

    def _review_by_filename(self, confidence_word="confident"):
        """The original sin: an assessment of a file that was never opened."""
        claim = new_claim(
            "model",
            "run_detail.py implements pagination correctly and handles the empty case",
            subject=PAGE, relation="implements", obj="pagination",
            confidence_word=confidence_word,
            evidence=(Evidence(kind="file", locator=PAGE),),
        )
        self.ledger.record_claim(claim)
        return claim

    def test_unopened_file_must_render_not_assessed(self):
        claim = self._review_by_filename()
        verdict = judge_and_record(claim, self.ledger)
        self.assertEqual(verdict.status, NOT_ASSESSED)
        self.assertEqual(verdict.tier, "not_assessed")
        self.assertEqual(verdict.rule, "unaccessed_reference")
        self.assertIn("never opened or run in this session", verdict.plain())

    def test_confident_prose_cannot_upgrade_standing(self):
        # The exact failure mode: maximum-confidence wording, zero access events.
        claim = self._review_by_filename(confidence_word="certain")
        verdict = judge(claim, self.ledger)
        self.assertEqual(verdict.status, NOT_ASSESSED)

    def test_conclusion_built_on_it_inherits_not_assessed(self):
        # One genuinely verified premise...
        opened = "chem_ui/app.py"
        content = "st.title('CHEM')"
        self.ledger.record_access("file", opened, content_hash=hash_content(content))
        good = new_claim(
            "model", "app.py registers the run_detail page",
            subject=opened, relation="registers", obj="run_detail",
            confidence_word="confident",
            evidence=(Evidence(kind="file", locator=opened,
                               content_hash=hash_content(content)),),
        )
        self.ledger.record_claim(good)
        good_verdict = judge_and_record(good, self.ledger)
        self.assertEqual(good_verdict.status, AGREE)

        # ...composed with the unopened review: the composite MUST inherit the poison.
        bad = self._review_by_filename()
        bad_verdict = judge_and_record(bad, self.ledger)

        conclusion = compose(
            [(good, good_verdict), (bad, bad_verdict)],
            conclusion_text="the CHEM UI review is complete and positive",
        )
        self.assertEqual(conclusion.status, NOT_ASSESSED)
        self.assertEqual(conclusion.confidence, 0.0)
        self.assertIn(bad.id, conclusion.weakest_ids)
        self.assertIn("never opened", conclusion.plain())

    def test_actually_opening_the_file_is_the_only_cure(self):
        claim = self._review_by_filename()
        self.assertEqual(judge(claim, self.ledger).status, NOT_ASSESSED)

        # The only path from not_assessed to verified is a real access event.
        self.ledger.record_access("file", PAGE)
        verdict = judge(claim, self.ledger)
        self.assertEqual(verdict.status, AGREE)
        self.assertEqual(verdict.tier, "measured")


if __name__ == "__main__":
    unittest.main()
