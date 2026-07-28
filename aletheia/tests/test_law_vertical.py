# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""Law vertical: the three failure classes land the right verdicts, offline.

Uses a fake transport — the suite never touches the network. Skipped entirely if
eyecite (the vertical's optional dependency) is not installed.
"""

import json
import re
import tempfile
import unittest
import urllib.parse
from pathlib import Path

try:
    import eyecite  # noqa: F401
    HAVE_EYECITE = True
except ImportError:
    HAVE_EYECITE = False

if HAVE_EYECITE:
    from aletheia import AGREE, NOT_ASSESSED, Ledger
    from verticals.law import certificate
    from verticals.law.citations import extract_authorities, join_pdf_pages
    from verticals.law.retrieval import CourtListener
    from verticals.law.standing import check_brief, names_agree

# One real-shaped fake database. 556 U.S. 662 exists as Iqbal; 999 F.3d 999 exists
# but belongs to a different case; 925 F.3d 1339 does not exist.
DB = {
    "556 U.S. 662": {"caseName": "Ashcroft v. Iqbal", "cluster_id": 145875,
                     "absolute_url": "/opinion/145875/ashcroft-v-iqbal/",
                     "dateFiled": "2009-05-18"},
    "999 F.3d 999": {"caseName": "Smith v. Jones Trucking", "cluster_id": 42,
                     "absolute_url": "/opinion/42/smith-v-jones/",
                     "dateFiled": "2021-01-01"},
    # The API can resolve an interior reporter page to the opinion. The cluster's
    # canonical starting page must still control whether the citation verifies.
    "508 U.S. 130": {"caseName": "Deal v. United States", "cluster_id": 43,
                     "absolute_url": "/opinion/43/deal-v-united-states/",
                     "dateFiled": "1993-05-17", "canonical": "508 U.S. 129"},
}
IQBAL_TEXT = ("Threadbare recitals of the elements of a cause of action, supported by "
              "mere conclusory statements, do not suffice.")

TRUE_NAME_VARIANTS = (
    ("U.S. v. Va.", "United States v. Virginia"),
    ("King v. Gov. of N.J.", "King v. Governor of the State of New Jersey"),
    ("Ball v. United States", "United States v. Ball"),
    ("Garces v. U.S. Att'y Gen.",
     "Roberto Garces v. United States Attorney General"),
    ("Herrera-Inirio v. INS",
     "Herrera-Inirio v. Immigration & Naturalization Service"),
    ("Walters v. Metro. Educ. Enters., Inc.",
     "Walters v. Metropolitan Educational Enterprises, Inc."),
    ("United States v. Kelly", "United States v. John C. Kelley"),
    ("DHS v. Regents of the Univ. of Cal.",
     "Department of Homeland Security v. Regents of Univ. of Cal."),
)

DANGEROUS_NAME_COLLISIONS = (
    ("Biden v. Nebraska", "United States v. Andreas Tamberg"),
    ("Ting v. U.S.",
     "American Federation of State, County & Municipal Employees v. Tristano"),
    ("Timbs v. Indiana", "Roy Bessler v. State of Indiana"),
    ("Parham v. J.R.", "Mirabelli v. Bonta"),
    ("National Rifle Association v. Bondi", "Picon v. United States"),
    ("Wolford v. Lopez", "May v. Bonta"),
    ("United States v. Nixon", "United States v. Scheiner"),
)


def fake_transport(url: str, headers: dict, data: bytes | None = None):
    if '/citation-lookup/' in url:
        if headers.get('Authorization') != 'Token test-token':
            return 401, b'{}'
        form = urllib.parse.parse_qs((data or b'').decode())
        cites = form.get('text', [''])[0].split('; ')
        result = []
        for cite in cites:
            hit = DB.get(cite)
            if not hit:
                result.append({'citation': cite, 'normalized_citations': [cite],
                               'status': 404, 'error_message': 'Citation not found',
                               'clusters': []})
            else:
                cluster = {
                    'id': hit['cluster_id'], 'case_name': hit['caseName'],
                    'absolute_url': hit['absolute_url'],
                    'date_filed': hit['dateFiled'],
                }
                canonical = hit.get('canonical', cite)
                match = re.fullmatch(r'(\d+)\s+(.+?)\s+(\S+)', canonical)
                if match:
                    cluster['citations'] = [{
                        'volume': match.group(1), 'reporter': match.group(2),
                        'page': match.group(3), 'type': 1,
                    }]
                result.append({'citation': cite, 'normalized_citations': [cite],
                               'status': 200, 'error_message': '',
                               'clusters': [cluster]})
        return 200, json.dumps(result).encode()
    q = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)
    if "/search/" in url:
        hit = DB.get(q.get("citation", [""])[0])
        body = {"count": 1, "results": [hit]} if hit else {"count": 0, "results": []}
        return 200, json.dumps(body).encode()
    if "/opinions/" in url:
        if headers.get("Authorization") != "Token test-token":
            return 401, b"{}"
        if q.get("cluster", [""])[0] == "145875":
            return 200, json.dumps({"results": [{"plain_text": IQBAL_TEXT}]}).encode()
        return 200, json.dumps({"results": []}).encode()
    return 404, b"{}"


@unittest.skipUnless(HAVE_EYECITE, "eyecite not installed")
class LawVertical(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.ledger = Ledger(Path(self._tmp.name) / "s.jsonl")

    def tearDown(self):
        self._tmp.cleanup()

    def _run(self, text, token=""):
        # token="" (not None) so the client never falls back to the real env var.
        client = CourtListener(token=token, transport=fake_transport)
        return check_brief(text, self.ledger, client)

    def test_real_citation_with_matching_name_verifies(self):
        _, results, overall = self._run(
            "In Ashcroft v. Iqbal, 556 U.S. 662 (2009), the Court held things.")
        self.assertEqual(results[0].status, AGREE)
        self.assertEqual(overall.status, AGREE)

    def test_distant_quote_is_not_attributed_to_authority(self):
        quote = chr(34)
        text = ('Ashcroft v. Iqbal, 556 U.S. 662 (2009). ' + ('background ' * 80)
                + quote + 'This long quotation belongs to later discussion, not Iqbal.'
                + quote)
        _, authorities = extract_authorities(text)
        self.assertEqual(authorities[0].quotes, ())

    def test_nearby_different_cases_are_not_merged_as_parallel_cites(self):
        _, authorities = extract_authorities(
            'Alpha v. Beta, 100 F.4th 200. Gamma v. Delta, 101 F.4th 201.')
        self.assertEqual(len(authorities), 2)

    def test_actual_parallel_cites_stay_one_authority(self):
        _, authorities = extract_authorities(
            'Ashcroft v. Iqbal, 556 U.S. 662, 129 S. Ct. 1937 (2009).')
        self.assertEqual(len(authorities), 1)
        self.assertEqual(authorities[0].cites,
                         ('556 U.S. 662', '129 S. Ct. 1937'))

    def test_pdf_page_label_does_not_split_cross_page_citation(self):
        text = join_pdf_pages([
            'The line cites Romer v. ',
            '\n\n14\nEvans, 517 U.S. 620 (1996).',
        ])
        _, authorities = extract_authorities(text)
        self.assertEqual(authorities[0].case_name, 'Romer v. Evans')
        self.assertEqual(authorities[0].cites, ('517 U.S. 620',))

    def test_nearby_caption_is_recovered_for_unnamed_string_cite(self):
        _, authorities = extract_authorities(
            'The Court followed Romer v. Evans in later cases. '
            'See 517 U.S. 620 (1996).')
        self.assertEqual(authorities[0].case_name, 'Romer v. Evans')

    def test_distant_caption_is_not_borrowed_for_unnamed_cite(self):
        text = ('Romer v. Evans was discussed. ' + ('unrelated analysis ' * 30)
                + 'See 517 U.S. 620 (1996).')
        _, authorities = extract_authorities(text)
        self.assertIsNone(authorities[0].case_name)

    def test_caption_name_split_at_pdf_line_end_is_rejoined(self):
        fixtures = (
            ('Califano v. Web-\nster, 430 U.S. 313 (1977).',
             'Califano v. Webster'),
            ('See United States v. Han-\nsen, 599 U.S. 762 (2023).',
             'See United States v. Hansen'),
            ('United States v. Poin-\ndexter, 951 F.2d 369 (1991).',
             'United States v. Poindexter'),
            ('United States v. La-\nnier, 520 U.S. 259 (1997).',
             'United States v. Lanier'),
        )
        for text, expected in fixtures:
            with self.subTest(expected=expected):
                _, authorities = extract_authorities(text)
                self.assertEqual(authorities[0].case_name, expected)

    def test_fabricated_citation_is_not_assessed(self):
        _, results, _ = self._run(
            "See Varghese v. China Southern Airlines Co., 925 F.3d 1339 (11th Cir. 2019).")
        self.assertEqual(results[0].status, NOT_ASSESSED)
        self.assertFalse(results[0].lookup.found)

    def test_token_tier_uses_exact_citation_lookup(self):
        _, results, _ = self._run(
            'In Ashcroft v. Iqbal, 556 U.S. 662 (2009), the Court held things.',
            token='test-token')
        self.assertIn('exact citation lookup', results[0].lookup.note)

    def test_token_tier_batches_all_citations_in_one_lookup(self):
        calls = []

        def counting_transport(url, headers, data=None):
            calls.append(url)
            return fake_transport(url, headers, data)

        client = CourtListener(token='test-token', transport=counting_transport)
        check_brief(
            'Ashcroft v. Iqbal, 556 U.S. 662 (2009). '
            'Varghese v. China Southern Airlines, 925 F.3d 1339 (2019).',
            self.ledger, client)
        exact_calls = [url for url in calls if '/citation-lookup/' in url]
        self.assertEqual(len(exact_calls), 1)

    def test_large_lookup_is_split_into_bounded_batches(self):
        calls = []

        def counting_transport(url, headers, data=None):
            calls.append(url)
            return fake_transport(url, headers, data)

        client = CourtListener(token='test-token', transport=counting_transport)
        client.lookup_many([f'{volume} U.S. 1' for volume in range(41)])
        exact_calls = [url for url in calls if '/citation-lookup/' in url]
        self.assertEqual(len(exact_calls), 5)

    def test_exact_lookup_cache_avoids_duplicate_network_calls(self):
        calls = []

        def counting_transport(url, headers, data=None):
            calls.append(url)
            return fake_transport(url, headers, data)

        client = CourtListener(token='test-token', transport=counting_transport)
        client.lookup_many(['556 U.S. 662'])
        client.lookup_many(['556 U.S. 662'])
        exact_calls = [url for url in calls if '/citation-lookup/' in url]
        self.assertEqual(len(exact_calls), 1)

    def test_real_cite_wrong_case_is_caught(self):
        # The citation exists — but it belongs to Smith v. Jones Trucking.
        _, results, _ = self._run(
            "In Varghese v. China Southern Airlines Co., 999 F.3d 999 (9th Cir. 2021), ...")
        self.assertEqual(results[0].status, NOT_ASSESSED)
        self.assertIs(results[0].name_match, False)
        self.assertEqual(results[0].lookup.case_name, "Smith v. Jones Trucking")

    def test_interior_reporter_page_is_not_a_canonical_citation(self):
        _, results, _ = self._run(
            "Deal v. United States, 508 U.S. 130 (1993).", token='test-token')
        self.assertEqual(results[0].status, NOT_ASSESSED)
        self.assertFalse(results[0].lookup.found)
        self.assertIn('canonical citation', results[0].lookup.note)

    def test_one_bad_authority_poisons_the_document(self):
        _, results, overall = self._run(
            "Ashcroft v. Iqbal, 556 U.S. 662 (2009) is real. "
            "But Varghese v. China Southern Airlines Co., 925 F.3d 1339 (11th Cir. 2019) is not.")
        self.assertEqual({r.status for r in results}, {AGREE, NOT_ASSESSED})
        self.assertEqual(overall.status, NOT_ASSESSED)
        self.assertEqual(overall.confidence, 0.0)

    def test_quote_verified_against_opinion_text(self):
        _, results, _ = self._run(
            'In Ashcroft v. Iqbal, 556 U.S. 662 (2009), the Court said '
            '"Threadbare recitals of the elements of a cause of action" are not enough.',
            token="test-token")
        (q,) = results[0].quote_checks
        self.assertTrue(q.ok)
        self.assertEqual(results[0].status, AGREE)

    def test_fabricated_quote_is_caught(self):
        _, results, _ = self._run(
            'Ashcroft v. Iqbal, 556 U.S. 662 (2009) states that "all pleadings shall be '
            'construed liberally in favor of tolling whenever equity demands".',
            token="test-token")
        (q,) = results[0].quote_checks
        self.assertFalse(q.ok)
        self.assertEqual(results[0].status, NOT_ASSESSED)  # bad quote poisons the authority

    def test_without_token_quotes_are_refused_not_skipped(self):
        _, results, _ = self._run(
            'Ashcroft v. Iqbal, 556 U.S. 662 (2009) says "Threadbare recitals of the '
            'elements of a cause of action, supported by mere conclusory statements".')
        (q,) = results[0].quote_checks
        self.assertIsNone(q.ok)
        self.assertEqual(results[0].status, NOT_ASSESSED)  # unchecked is not verified

    def test_citation_only_mode_does_not_fetch_opinion_text(self):
        calls = []

        def counting_transport(url, headers, data=None):
            calls.append(url)
            return fake_transport(url, headers, data)

        client = CourtListener(token='test-token', transport=counting_transport)
        _, results, _ = check_brief(
            'Ashcroft v. Iqbal, 556 U.S. 662 (2009) says '
            + chr(34) + 'a substantial quotation that would normally be checked'
            + chr(34) + '.', self.ledger, client, check_quotes=False)
        self.assertEqual(results[0].status, AGREE)
        self.assertFalse(any('/opinions/' in url for url in calls))

    def test_certificate_carries_scope_and_chain_head(self):
        _, results, overall = self._run(
            "Ashcroft v. Iqbal, 556 U.S. 662 (2009).")
        text, payload = certificate.build(results, overall, self.ledger, "b.txt", "abc123")
        self.assertIn("SCOPE AND LIMITS", text)
        self.assertIn("does NOT certify", text)
        self.assertIn(self.ledger.chain_head(), text)
        self.assertEqual(payload["ledger"]["chain_head"], self.ledger.chain_head())

    def test_certificate_turns_failures_into_review_actions(self):
        _, results, overall = self._run(
            'Varghese v. China Southern Airlines, 925 F.3d 1339 (2019).')
        text, _ = certificate.build(
            results, overall, self.ledger, 'brief.txt', 'abc123')
        self.assertIn('REVIEW QUEUE', text)
        self.assertIn('Correct the citation or retrieve the authority', text)

    def test_unconfirmable_resolution_fails_closed(self):
        # A bare cite with no parseable case name resolves in the database, but
        # nothing confirms it's the case the writer meant: NOT verified.
        _, results, _ = self._run("The rule is settled. 556 U.S. 662 (2009).")
        self.assertEqual(results[0].status, NOT_ASSESSED)
        self.assertTrue(results[0].lookup.found)
        self.assertIsNone(results[0].name_match)

    def test_name_matching_rules(self):
        self.assertTrue(names_agree("Varghese v. China Southern", "Varghese v. China So. Airlines"))
        self.assertFalse(names_agree("Varghese v. China Southern", "Smith v. Jones Trucking"))
        self.assertIsNone(names_agree(None, "Smith v. Jones"))

    def test_bluebook_variants_and_reversed_captions_match(self):
        for brief_name, database_name in TRUE_NAME_VARIANTS:
            with self.subTest(brief_name=brief_name, database_name=database_name):
                self.assertIs(names_agree(brief_name, database_name), True)

    def test_fuzzy_database_collisions_remain_rejected(self):
        for brief_name, database_name in DANGEROUS_NAME_COLLISIONS:
            with self.subTest(brief_name=brief_name, database_name=database_name):
                self.assertIsNot(names_agree(brief_name, database_name), True)


if __name__ == "__main__":
    unittest.main()
