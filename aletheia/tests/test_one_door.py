# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""Committed state is unreachable except via commit(); expiry works (GRAMMAR.md section 5)."""

import tempfile
import unittest
from pathlib import Path

from aletheia import (
    AGREE, Evidence, Ledger, Verdict, hash_content, judge_and_record, new_claim,
)


class OneDoorBase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.path = Path(self._tmp.name) / "session.jsonl"
        self.ledger = Ledger(self.path)

    def tearDown(self):
        self._tmp.cleanup()

    def _verified_claim(self, subject="a.py", relation="defines", obj="f"):
        content = f"# {subject}"
        self.ledger.record_access("file", subject, content_hash=hash_content(content))
        claim = new_claim("model", f"{subject} {relation} {obj}",
                          subject=subject, relation=relation, obj=obj,
                          evidence=(Evidence("file", subject, hash_content(content)),))
        self.ledger.record_claim(claim)
        return claim


class TestTheDoor(OneDoorBase):
    def test_recording_a_claim_does_not_commit_it(self):
        claim = self._verified_claim()
        self.assertEqual(self.ledger.committed(), {})

    def test_commit_without_verdict_is_refused(self):
        claim = self._verified_claim()
        with self.assertRaisesRegex(ValueError, "no verdict"):
            self.ledger.commit(claim.id)

    def test_only_agree_verdicts_commit(self):
        claim = new_claim("model", "unread.py is fine",
                          evidence=(Evidence("file", "unread.py"),))
        self.ledger.record_claim(claim)
        judge_and_record(claim, self.ledger)  # not_assessed
        with self.assertRaisesRegex(ValueError, "only 'agree'"):
            self.ledger.commit(claim.id)
        self.assertEqual(self.ledger.committed(), {})

    def test_happy_path_through_the_door(self):
        claim = self._verified_claim()
        verdict = judge_and_record(claim, self.ledger)
        self.assertEqual(verdict.status, AGREE)
        self.ledger.commit(claim.id)
        self.assertIn(claim.id, self.ledger.committed())

    def test_forged_verdict_fails_reproduction(self):
        # An 'agree' verdict nobody derived: the door re-runs the judge and refuses.
        claim = new_claim("model", "the moon is made of cheese",
                          subject="moon", relation="made_of", obj="cheese")
        self.ledger.record_claim(claim)
        forged = Verdict(id="vd-forged000000", claim_id=claim.id, status=AGREE,
                         rule="evidence_resolves", reason="trust me", tier="measured",
                         checked=(), timestamp=claim.timestamp)
        self.ledger.record_verdict(forged)
        with self.assertRaisesRegex(ValueError, "does not reproduce"):
            self.ledger.commit(claim.id)
        self.assertEqual(self.ledger.committed(), {})

    def test_stale_verdict_fails_reproduction(self):
        # Judged AGREE, but committed memory moved on and now contradicts it.
        first = self._verified_claim(subject="core/config.py",
                                     relation="line_count", obj="412")
        judge_and_record(first, self.ledger)
        self.ledger.commit(first.id)

        second = self._verified_claim(subject="core/config.py",
                                      relation="line_count", obj="9000")
        # (judged before first was committed, in some imagined ordering — simulate by
        # recording a verdict that no longer reproduces against current memory)
        stale = Verdict(id="vd-stale0000000", claim_id=second.id, status=AGREE,
                        rule="evidence_resolves", reason="was true once", tier="measured",
                        checked=(), timestamp=second.timestamp)
        self.ledger.record_verdict(stale)
        with self.assertRaisesRegex(ValueError, "does not reproduce"):
            self.ledger.commit(second.id)

    def test_committed_view_is_a_copy(self):
        claim = self._verified_claim()
        judge_and_record(claim, self.ledger)
        self.ledger.commit(claim.id)
        view = self.ledger.committed()
        view.clear()
        self.assertIn(claim.id, self.ledger.committed())


class TestExpiry(OneDoorBase):
    def test_expire_defaults_to_unjudged_claims(self):
        judged = self._verified_claim(subject="a.py")
        judge_and_record(judged, self.ledger)
        unjudged = new_claim("model", "never judged")
        self.ledger.record_claim(unjudged)

        expired = self.ledger.expire()
        self.assertEqual(expired, [unjudged.id])
        self.assertTrue(self.ledger.is_expired(unjudged.id))
        self.assertFalse(self.ledger.is_expired(judged.id))

    def test_expired_claims_can_never_commit(self):
        claim = self._verified_claim()
        self.ledger.expire([claim.id])
        judge_and_record(claim, self.ledger)  # even a later AGREE cannot resurrect it
        with self.assertRaisesRegex(ValueError, "expired"):
            self.ledger.commit(claim.id)


class TestReplay(OneDoorBase):
    def test_fresh_process_reproduces_state_by_replay_alone(self):
        claim = self._verified_claim()
        judge_and_record(claim, self.ledger)
        self.ledger.commit(claim.id)
        self.ledger.expire([])  # no-op is fine

        resumed = Ledger(self.path)
        self.assertIn(claim.id, resumed.committed())
        self.assertEqual(resumed.committed()[claim.id].text, claim.text)
        self.assertIsNotNone(resumed.verdict_for(claim.id))

    def test_tampered_ledger_is_detected_and_located(self):
        # Alter one recorded event in place: replay must refuse, naming the line.
        claim = self._verified_claim()
        judge_and_record(claim, self.ledger)
        self.ledger.commit(claim.id)

        lines = self.path.read_text(encoding="utf-8").splitlines()
        lines[1] = lines[1].replace('"speaker": "model"', '"speaker": "user"')
        self.path.write_text("\n".join(lines) + "\n", encoding="utf-8")

        with self.assertRaisesRegex(ValueError, "session.jsonl:2.*hash chain broken"):
            Ledger(self.path)

    def test_deleting_an_event_breaks_the_chain(self):
        claim = self._verified_claim()
        judge_and_record(claim, self.ledger)

        lines = self.path.read_text(encoding="utf-8").splitlines()
        del lines[1]  # excise the claim event, keep the verdict
        self.path.write_text("\n".join(lines) + "\n", encoding="utf-8")

        with self.assertRaisesRegex(ValueError, "hash chain broken"):
            Ledger(self.path)

    def test_unknown_event_type_refuses_to_half_read(self):
        self.path.write_text(
            '{"v": 1, "id": "zz-000000000000", "ts": "now", "type": "mystery"}\n',
            encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "unknown event type"):
            Ledger(self.path)


if __name__ == "__main__":
    unittest.main()
