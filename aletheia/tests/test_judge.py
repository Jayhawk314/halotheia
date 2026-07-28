# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""Every judge rule, positive and negative, plus precedence (GRAMMAR.md section 6)."""

import tempfile
import unittest
from pathlib import Path

from aletheia import (
    AGREE, HOLLOW, NOT_ASSESSED, ORPHAN, REJECT, Evidence, Ledger, hash_content,
    judge, judge_and_record, new_claim,
)


class JudgeBase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.ledger = Ledger(Path(self._tmp.name) / "session.jsonl")

    def tearDown(self):
        self._tmp.cleanup()

    def _commit_measured(self, subject="core/config.py", relation="line_count", obj="412"):
        """Route a claim through the front door so committed memory has one entry."""
        content = f"# {subject}"
        self.ledger.record_access("file", subject, content_hash=hash_content(content))
        claim = new_claim(
            "model", f"{subject} {relation} is {obj}",
            subject=subject, relation=relation, obj=obj,
            evidence=(Evidence(kind="file", locator=subject,
                               content_hash=hash_content(content)),),
        )
        self.ledger.record_claim(claim)
        judge_and_record(claim, self.ledger)
        self.ledger.commit(claim.id)
        return claim


class TestAgree(JudgeBase):
    def test_agree_with_matching_hash(self):
        content = "def f(): pass"
        self.ledger.record_access("file", "a.py", content_hash=hash_content(content))
        claim = new_claim("model", "a.py defines f", subject="a.py",
                          evidence=(Evidence("file", "a.py", hash_content(content)),))
        self.ledger.record_claim(claim)
        verdict = judge(claim, self.ledger)
        self.assertEqual(verdict.status, AGREE)
        self.assertEqual(verdict.tier, "measured")
        self.assertEqual(verdict.rule, "evidence_resolves")

    def test_agree_without_hashes(self):
        # Hash comparison only applies when BOTH sides carry one.
        self.ledger.record_access("command", "pytest -q")
        claim = new_claim("model", "the tests pass",
                          evidence=(Evidence("command", "pytest -q"),))
        self.ledger.record_claim(claim)
        self.assertEqual(judge(claim, self.ledger).status, AGREE)

    def test_agree_via_committed_claim_is_derived_tier(self):
        committed = self._commit_measured()
        claim = new_claim("model", "config is mid-sized",
                          evidence=(Evidence("committed_claim", committed.id),))
        self.ledger.record_claim(claim)
        verdict = judge(claim, self.ledger)
        self.assertEqual(verdict.status, AGREE)
        self.assertEqual(verdict.tier, "derived")


class TestNotAssessed(JudgeBase):
    def test_unaccessed_reference(self):
        claim = new_claim("model", "b.py is well tested",
                          evidence=(Evidence("file", "b.py"),))
        self.ledger.record_claim(claim)
        verdict = judge(claim, self.ledger)
        self.assertEqual(verdict.status, NOT_ASSESSED)
        self.assertEqual(verdict.rule, "unaccessed_reference")

    def test_stale_hash_is_not_assessed(self):
        self.ledger.record_access("file", "c.py", content_hash=hash_content("old"))
        claim = new_claim("model", "c.py says old",
                          evidence=(Evidence("file", "c.py", hash_content("new")),))
        self.ledger.record_claim(claim)
        verdict = judge(claim, self.ledger)
        self.assertEqual(verdict.status, NOT_ASSESSED)
        self.assertIn("stale", verdict.checked[0]["why"])

    def test_one_unread_citation_poisons_mixed_evidence(self):
        # Precedence: rule 2 fires before rule 3 even when other evidence resolves.
        self.ledger.record_access("file", "read.py")
        claim = new_claim("model", "read.py and unread.py are consistent",
                          evidence=(Evidence("file", "read.py"),
                                    Evidence("file", "unread.py")))
        self.ledger.record_claim(claim)
        self.assertEqual(judge(claim, self.ledger).status, NOT_ASSESSED)


class TestHollowOrphan(JudgeBase):
    def test_hollow_when_connected_but_receipt_free(self):
        self._commit_measured(subject="core/config.py")
        claim = new_claim("model", "core/config.py is probably fine to ship",
                          subject="core/config.py", relation="quality", obj="fine",
                          confidence_word="likely")
        self.ledger.record_claim(claim)
        verdict = judge(claim, self.ledger)
        self.assertEqual(verdict.status, HOLLOW)
        self.assertEqual(verdict.rule, "connected_but_receipt_free")
        self.assertIn("nothing was actually checked", verdict.plain())

    def test_hollow_via_committed_parent(self):
        committed = self._commit_measured()
        claim = new_claim("model", "therefore the module is small",
                          parents=(committed.id,))
        self.ledger.record_claim(claim)
        self.assertEqual(judge(claim, self.ledger).status, HOLLOW)

    def test_orphan_when_nothing_connects(self):
        claim = new_claim("model", "the moon is made of cheese",
                          subject="moon", relation="made_of", obj="cheese")
        self.ledger.record_claim(claim)
        verdict = judge(claim, self.ledger)
        self.assertEqual(verdict.status, ORPHAN)
        self.assertEqual(verdict.rule, "no_ground_no_connection")

    def test_unresolved_committed_claim_citation_is_orphan(self):
        # Citing a claim id that is not committed grounds nothing (GRAMMAR.md rule 4
        # requires *no* evidence for HOLLOW; a dud citation falls through to ORPHAN).
        claim = new_claim("model", "as established earlier",
                          evidence=(Evidence("committed_claim", "cl-doesnotexist00"),))
        self.ledger.record_claim(claim)
        self.assertEqual(judge(claim, self.ledger).status, ORPHAN)


class TestReject(JudgeBase):
    def test_contradiction_with_committed_memory(self):
        self._commit_measured(obj="412")
        claim = new_claim("model", "config.py has 388 lines",
                          subject="core/config.py", relation="line_count", obj="388")
        self.ledger.record_claim(claim)
        verdict = judge(claim, self.ledger)
        self.assertEqual(verdict.status, REJECT)
        self.assertEqual(verdict.rule, "contradicts_committed")

    def test_numeric_tolerance_is_not_a_contradiction(self):
        # 410 vs 412 is within the 5% coherence tolerance: not REJECT.
        self._commit_measured(obj="412")
        claim = new_claim("model", "config.py has about 410 lines",
                          subject="core/config.py", relation="line_count", obj="410")
        self.ledger.record_claim(claim)
        self.assertEqual(judge(claim, self.ledger).status, HOLLOW)  # connected, no receipt

    def test_reject_beats_evidence(self):
        # Precedence: rule 1 fires even when the claim carries resolving evidence.
        self._commit_measured(obj="412")
        self.ledger.record_access("file", "other.py")
        claim = new_claim("model", "config.py has 100 lines",
                          subject="core/config.py", relation="line_count", obj="100",
                          evidence=(Evidence("file", "other.py"),))
        self.ledger.record_claim(claim)
        self.assertEqual(judge(claim, self.ledger).status, REJECT)


class TestJudgeScope(JudgeBase):
    def test_non_assertions_are_not_judged(self):
        question = new_claim("user", "does config.py handle unicode?", kind="question")
        self.ledger.record_claim(question)
        with self.assertRaises(ValueError):
            judge(question, self.ledger)


if __name__ == "__main__":
    unittest.main()
