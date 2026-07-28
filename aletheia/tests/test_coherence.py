# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""Session coherence: contradictions across the session are caught (GRAMMAR.md section 8)."""

import tempfile
import unittest
from pathlib import Path

from aletheia import Ledger, coherence_check, new_claim


class TestCoherence(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.ledger = Ledger(Path(self._tmp.name) / "session.jsonl")

    def tearDown(self):
        self._tmp.cleanup()

    def test_numeric_disagreement_flags_both(self):
        a = new_claim("model", "config has 412 lines",
                      subject="core/config.py", relation="line_count", obj="412")
        b = new_claim("model", "config has 388 lines",
                      subject="core/config.py", relation="line_count", obj="388")
        violations = coherence_check([a, b])
        self.assertEqual(len(violations), 1)
        self.assertCountEqual(violations[0]["claim_ids"], [a.id, b.id])

    def test_within_tolerance_is_coherent(self):
        a = new_claim("model", "about 412", subject="core/config.py",
                      relation="line_count", obj="412")
        b = new_claim("model", "about 410", subject="core/config.py",
                      relation="line_count", obj="410")
        self.assertEqual(coherence_check([a, b]), [])

    def test_string_objects_compare_normalized(self):
        a = new_claim("model", "written in Python", subject="aletheia",
                      relation="language", obj="Python")
        b = new_claim("user", "it's python", subject="Aletheia",
                      relation="language", obj="  python ")
        self.assertEqual(coherence_check([a, b]), [])

        c = new_claim("model", "written in Rust", subject="aletheia",
                      relation="language", obj="Rust")
        self.assertEqual(len(coherence_check([a, c])), 1)

    def test_cross_speaker_contradiction_is_caught(self):
        # The user's constraint and the model's claim disagree: both get flagged.
        constraint = new_claim("user", "budget is 500 dollars", kind="constraint",
                               subject="project", relation="budget_usd", obj="500")
        claim = new_claim("model", "this fits the 800 dollar budget",
                          subject="project", relation="budget_usd", obj="800")
        violations = coherence_check([constraint, claim], self.ledger)
        self.assertEqual(len(violations), 1)

    def test_flags_are_recorded_in_the_ledger(self):
        a = new_claim("model", "412 lines", subject="x", relation="n", obj="412")
        b = new_claim("model", "100 lines", subject="x", relation="n", obj="100")
        self.ledger.record_claim(a)
        self.ledger.record_claim(b)
        coherence_check([a, b], self.ledger)
        flags = [line for line in
                 (Path(self.ledger.path).read_text(encoding="utf-8").splitlines())
                 if '"type": "flag"' in line]
        self.assertEqual(len(flags), 1)

    def test_free_text_claims_are_skipped(self):
        a = new_claim("model", "no triple here")
        b = new_claim("model", "nor here")
        self.assertEqual(coherence_check([a, b]), [])


if __name__ == "__main__":
    unittest.main()
