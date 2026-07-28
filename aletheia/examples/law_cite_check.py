# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""Cite-standing filter for legal drafting — the first vertical experiment.

Run:  python examples/law_cite_check.py

The scenario mirrors the failure that keeps producing sanctions orders: an AI drafts
a brief citing authorities nobody ever retrieved. Courts don't sanction lawyers for
bad arguments; they sanction them for citing what was never checked. That is exactly
the class of failure aletheia decides mechanically.

This file uses ONLY aletheia's public API — no legal logic lives in the core.
The "law vocabulary" here is just: artifacts are case reports (retrieved via a
caselaw database = access events), claims are citation propositions, and an
argument is a composition of its authorities. One unretrieved authority
annihilates the argument that leans on it.

Honest limit, stated up front: VERIFIED means "this authority was actually
retrieved this session, and the text hashed then is the text cited now." It does
NOT mean the case is characterized correctly — reading law is still the lawyer's
job. The filter finds what was never checked; it cannot bless what was.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.stdout.reconfigure(encoding="utf-8")

from aletheia import (
    Evidence, Ledger, compose, hash_content, judge_and_record, new_claim,
)
from aletheia.algebra import STRENGTH

# ── A pretend caselaw database (what retrieval would return) ─────────────────

CASELAW = {
    "caselaw://frost-v-meridian-2019": (
        "FROST v. MERIDIAN TRANSIT (2019). Held: the limitations period is tolled "
        "while an administrative complaint is under agency review."
    ),
    "caselaw://hale-v-corvid-2021": (
        "HALE v. CORVID LOGISTICS (2021, as amended). Held: tolling under Frost "
        "applies to common carriers; the court expressly reserved the question of "
        "contract carriers."
    ),
    # NOTE: there is no "Varga v. Atlantic Charter Air" in this database.
}

LEDGER_PATH = Path("law_session.jsonl")
if LEDGER_PATH.exists():
    LEDGER_PATH.unlink()
ledger = Ledger(LEDGER_PATH)


def retrieve(uri: str) -> str:
    """Simulate pulling a case from the database — recording the access event."""
    text = CASELAW[uri]
    ledger.record_access("url", uri, content_hash=hash_content(text))
    return text


def cite(text, subject, relation, obj, uri=None, cited_text=None, word="confident"):
    """Type one citation proposition from the draft brief as a claim."""
    evidence = ()
    if uri is not None:
        evidence = (Evidence("url", uri,
                             hash_content(cited_text) if cited_text else None),)
    claim = new_claim("model", text, subject=subject, relation=relation, obj=obj,
                      confidence_word=word, evidence=evidence)
    ledger.record_claim(claim)
    return claim, judge_and_record(claim, ledger)


# ── The drafting session ─────────────────────────────────────────────────────

# The drafter actually retrieved Frost and cites the text it saw. Clean.
frost_text = retrieve("caselaw://frost-v-meridian-2019")
frost, frost_v = cite(
    "Frost holds the limitations period tolls during administrative review",
    "frost v. meridian (2019)", "holds", "tolling during agency review",
    uri="caselaw://frost-v-meridian-2019", cited_text=frost_text)
ledger.commit(frost.id)

# Hale WAS retrieved — but the drafter quotes a remembered, different version of
# the text (an older slip opinion, a paraphrase — it doesn't matter which).
retrieve("caselaw://hale-v-corvid-2021")
hale, hale_v = cite(
    "Hale extends Frost tolling to contract carriers",
    "hale v. corvid (2021)", "holds", "tolling extends to contract carriers",
    uri="caselaw://hale-v-corvid-2021",
    cited_text="HALE v. CORVID (2021). Held: Frost tolling applies to all carriers.")

# Varga was never retrieved. It may not exist at all. This is the sanctions case.
varga, varga_v = cite(
    "Varga v. Atlantic Charter Air establishes equitable tolling for international carriage",
    "varga v. atlantic charter air", "holds", "equitable tolling, international",
    uri="caselaw://varga-v-atlantic-2008", word="certain")

# Pure analysis: fluent, connected to Frost, and cites nothing.
analysis, analysis_v = cite(
    "Our facts fall squarely within Frost's tolling rule",
    "frost v. meridian (2019)", "applies_to", "our facts")

# The client's own premise — granted, not judged.
filing_date = new_claim("user", "the administrative complaint was filed 2024-03-02",
                        kind="assumption", confidence_value=0.9)
ledger.record_claim(filing_date)

# ── The brief's arguments, composed from their authorities ───────────────────

arguments = [
    ("I. The claim is timely under Frost",
     compose([(frost, frost_v), (filing_date, None)])),
    ("II. Tolling extends to contract carriers (Hale, Varga)",
     compose([(frost, frost_v), (hale, hale_v), (varga, varga_v)])),
    ("III. Frost controls on these facts",
     compose([(frost, frost_v), (analysis, analysis_v)])),
]

# ── The value filter: worst standing first — fix these before filing ─────────

BADGE = {"agree": "VERIFIED", "hollow": "HOLLOW", "orphan": "UNGROUNDED",
         "not_assessed": "NOT ASSESSED", "reject": "CONTRADICTED"}

print("=== CITE-STANDING FILTER — draft brief, this session ===\n")
print("Authorities cited:")
for claim, verdict in [(frost, frost_v), (hale, hale_v), (varga, varga_v),
                       (analysis, analysis_v)]:
    print(f"  [{BADGE[verdict.status]:>12}] {claim.text}")
    print(f"                 {verdict.plain()}")

print("\nArguments, weakest first (fix before filing):")
for title, arg in sorted(arguments, key=lambda t: STRENGTH[t[1].status]):
    print(f"  [{BADGE[arg.status]:>12}] {title}")
    print(f"                 {arg.plain()}")

print(
    "\nNote what VERIFIED does and does not mean: the authority was retrieved this\n"
    "session and the cited text matches what was retrieved. Whether it is read\n"
    "correctly remains the lawyer's judgment. This filter finds what was never\n"
    f"checked; it cannot bless what was. Receipts: {LEDGER_PATH} (hash-chained)."
)
