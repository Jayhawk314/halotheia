# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""Quantale decay, annihilator absorption, and the composition laws (GRAMMAR.md section 7)."""

import unittest

from aletheia import AGREE, HOLLOW, NOT_ASSESSED, ORPHAN, REJECT, Verdict, compose, new_claim


def _verdict(claim, status, tier="unjudged"):
    """Hand-built verdict for algebra tests; production verdicts come only from the judge."""
    return Verdict(id=f"vd-test{claim.id[-6:]}", claim_id=claim.id, status=status,
                   rule="test", reason="test fixture", tier=tier, checked=(),
                   timestamp=claim.timestamp)


def _assertion(conf, status=AGREE, text="premise"):
    claim = new_claim("model", text, confidence_value=conf)
    return claim, _verdict(claim, status)


class TestDecay(unittest.TestCase):
    def test_confidence_composes_multiplicatively(self):
        result = compose([_assertion(0.9), _assertion(0.75)])
        self.assertAlmostEqual(result.confidence, 0.675)
        self.assertEqual(result.status, AGREE)
        self.assertEqual(result.tier, "derived")

    def test_confidence_never_grows(self):
        premises = [_assertion(0.9), _assertion(0.95), _assertion(0.99)]
        result = compose(premises)
        for claim, _ in premises:
            self.assertLessEqual(result.confidence, claim.confidence_value)

    def test_associativity(self):
        a, b, c = _assertion(0.9), _assertion(0.8), _assertion(0.7)
        flat = compose([a, b, c])
        left = compose([compose([a, b]), c])
        right = compose([a, compose([b, c])])
        self.assertAlmostEqual(flat.confidence, left.confidence)
        self.assertAlmostEqual(flat.confidence, right.confidence)
        self.assertEqual(flat.status, left.status)
        self.assertEqual(flat.status, right.status)

    def test_order_invariance(self):
        a, b = _assertion(0.9), _assertion(0.6, status=HOLLOW)
        fwd, rev = compose([a, b]), compose([b, a])
        self.assertEqual(fwd.status, rev.status)
        self.assertEqual(fwd.confidence, rev.confidence)


class TestAnnihilator(unittest.TestCase):
    def test_each_annihilator_zeroes_confidence(self):
        for status in (HOLLOW, ORPHAN, NOT_ASSESSED, REJECT):
            result = compose([_assertion(0.97), _assertion(0.9, status=status)])
            self.assertEqual(result.status, status)
            self.assertEqual(result.confidence, 0.0)

    def test_status_is_min_over_premises(self):
        # REJECT is weakest: it wins over NOT_ASSESSED in the min.
        result = compose([_assertion(0.9, status=NOT_ASSESSED),
                          _assertion(0.9, status=REJECT)])
        self.assertEqual(result.status, REJECT)

    def test_veto_survives_nesting(self):
        # An annihilator buried one level down still absorbs the whole chain.
        inner = compose([_assertion(0.9, status=HOLLOW), _assertion(0.95)])
        outer = compose([inner, _assertion(0.99), _assertion(0.99)])
        self.assertEqual(outer.status, HOLLOW)
        self.assertEqual(outer.confidence, 0.0)

    def test_vetoes_are_never_averaged_away(self):
        # Nineteen strong premises cannot outvote one hollow one.
        premises = [_assertion(0.99) for _ in range(19)]
        premises.append(_assertion(0.99, status=HOLLOW))
        result = compose(premises)
        self.assertEqual(result.status, HOLLOW)
        self.assertEqual(result.confidence, 0.0)

    def test_weakest_premises_are_named(self):
        weak = _assertion(0.9, status=ORPHAN)
        result = compose([_assertion(0.9), weak])
        self.assertEqual(result.weakest_ids, (weak[0].id,))


class TestDeclaredPremises(unittest.TestCase):
    def test_assumption_decays_and_marks_conditional(self):
        assumption = new_claim("user", "traffic stays under 1k rps", kind="assumption",
                               confidence_value=0.5)
        result = compose([_assertion(0.9), (assumption, None)])
        self.assertEqual(result.status, AGREE)
        self.assertAlmostEqual(result.confidence, 0.45)
        self.assertEqual(result.assumption_ids, (assumption.id,))
        self.assertIn("Conditional on 1 assumption(s)", result.plain())

    def test_assumptions_alone_are_hollow(self):
        a = new_claim("user", "assume X", kind="assumption", confidence_value=0.8)
        b = new_claim("user", "assume Y", kind="constraint", confidence_value=0.9)
        result = compose([(a, None), (b, None)])
        self.assertEqual(result.status, HOLLOW)
        self.assertEqual(result.confidence, 0.0)

    def test_questions_can_never_be_premises(self):
        q = new_claim("user", "is it fast?", kind="question")
        with self.assertRaises(ValueError):
            compose([_assertion(0.9), (q, None)])

    def test_unjudged_assertion_is_an_error(self):
        claim = new_claim("model", "unjudged", confidence_value=0.9)
        with self.assertRaises(ValueError):
            compose([(claim, None)])


if __name__ == "__main__":
    unittest.main()
