# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

'''Law benchmark protocol helpers; the test suite never downloads corpus PDFs.'''

import unittest

from scripts.benchmark_law import (
    ExpectedAuthority, authority_matches, load_corpus, mutate_citation,
    mutation_text, page_range,
)
from verticals.law.citations import Authority


class LawBenchmark(unittest.TestCase):
    def test_corpus_is_five_hash_pinned_briefs(self):
        specs = load_corpus()
        self.assertEqual(len(specs), 5)
        self.assertGreaterEqual(sum(len(spec.expected) for spec in specs), 40)
        self.assertTrue(all(len(spec.sha256) == 64 for spec in specs))
        self.assertTrue(all(spec.source_url.startswith('https://') for spec in specs))

    def test_page_range_is_inclusive(self):
        self.assertEqual(page_range('2-4,7'), (2, 3, 4, 7))

    def test_mutation_changes_last_numeric_locator(self):
        self.assertEqual(mutate_citation('556 U.S. 662'), '556 U.S. 663')
        self.assertEqual(mutate_citation('80 F.4th 1245'), '80 F.4th 1246')

    def test_mutation_denominator_deduplicates_repeated_citations(self):
        text, count = mutation_text(load_corpus())
        self.assertEqual(count, 39)
        self.assertEqual(len(text.splitlines()), 39)

    def test_authority_match_accepts_parallel_cite_by_name(self):
        expected = ExpectedAuthority('Biden v. Nebraska', '600 U.S. 477')
        actual = Authority(
            cites=('143 S. Ct. 2355',), case_name='Biden v. Nebraska',
            context='', quotes=(), span=(0, 1))
        self.assertTrue(authority_matches(expected, actual))


if __name__ == '__main__':
    unittest.main()
