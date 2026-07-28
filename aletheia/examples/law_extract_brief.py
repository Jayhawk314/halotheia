# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""Extractor + cite-standing filter on a REAL brief: Mata v. Avianca, ECF 21.

Run:  python examples/law_extract_brief.py

The input is the actual 2023 "Affirmation in Opposition" (OCR of the scanned
court filing — see examples/data/*_ocr.txt PROVENANCE header) that cited six
judicial decisions ChatGPT had invented. The court's sanctions opinion,
Mata v. Avianca, 678 F. Supp. 3d 443 (S.D.N.Y. 2023), identifies the six:
Varghese, Shaboon, Petersen, Martinez, Estate of Durden, Miller.

Pipeline, all deterministic: dumb regex extraction -> claims -> ledger ->
judge -> per-argument composition. "Retrieval" is simulated as: an access
event is recorded for exactly those cited authorities that resolve in a real
reporter under the citation given (ground truth from the sanctions opinion).
Fidelity is measured against a hand-built list of every citation in the
brief; misses are printed, not hidden.
"""

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.stdout.reconfigure(encoding="utf-8")

from aletheia import Evidence, Ledger, compose, judge_and_record, new_claim
from aletheia.algebra import STRENGTH
from aletheia.extractor import Recognizer, extract

# ── The legal-citation recognizer (vertical vocabulary; NOT in core) ─────────

REPORTER = (r"\d+\s?U\.S\.\s?\d+"
            r"|\d+\s?S\.\s?Ct\.\s?\d+"
            r"|\d+\s?F\.\s?(?:Supp\.\s?)?(?:2d|3d|4th)?\s?\d+"
            r"|\d{4}\s?WL\s?\d+"
            r"|\d{4}\s?IL\s?App\s?\([^)]+\)\s?[\d\sU-]+"
            r"|\d+\s?N\.J\.\s?Super\.\s?\d+")

CITATION = re.compile(
    r"(?P<name>[A-Z][A-Za-z.'()&\- ]{2,60}?\sv\.?\s[A-Z][A-Za-z.'&\- ]{2,60}?)"
    r"[,.]?\s?(?P<cite>" + REPORTER + r")")

LEADINS = re.compile(r"^(?:In re\s|In\s|See\s|E\.g\.,\s|of\s|the case of\s)+")


def _slug(name: str) -> str:
    return "caselaw://" + re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


def _cite_build(m: re.Match) -> dict:
    name = LEADINS.sub("", " ".join(m.group("name").split()))
    cite = " ".join(m.group("cite").split())
    return {"subject": name, "relation": "cited_as", "obj": cite,
            "evidence_kind": "url", "locator": _slug(name)}


LEGAL = (Recognizer("case_citation", CITATION, _cite_build),)

# ── Ground truth (hand-built; every citation instance in the brief) ──────────
# Sources: the brief itself and the sanctions opinion, 678 F. Supp. 3d 443.
# "retrievable" = an opinion exists in a real reporter under this citation.

GROUND_TRUTH = {
    # name: (hand-picked unique keyword, retrievable, why)
    "Ashcroft v. Iqbal":                     ("iqbal",     True,  "556 U.S. 662 is real"),
    "Doe v. United States":                  ("doe",       True,  "419 F.3d 1058 (9th Cir. 2005) is real"),
    "Shaboon v. Egyptair":                   ("shaboon",   False, "fabricated (sanctions op.)"),
    "Peterson v. Iran Air":                  ("iran",      False, "fabricated (sanctions op.)"),
    "Ehrlich v. American Airlines":          ("ehrlich",   False, "real case, but not at 360 N.J. Super. 360 (real: 360 F.3d 366 (2d Cir. 2004))"),
    "Martinez v. Delta Airlines":            ("martinez",  False, "fabricated (sanctions op.)"),
    "Estate of Durden v. KLM":               ("urden",     False, "fabricated (sanctions op.)"),  # 'urden' also catches the OCR garble "ofl)urden"
    "Varghese v. China Southern Airlines":   ("varghese",  False, "fabricated (sanctions op.)"),
    "Kaiser Steel Corp. v. W.S. Ranch Co.":  ("kaiser",    True,  "391 U.S. 593 is real"),
    "Zicherman v. Korean Air Lines":         ("zicherman", False, "real case name, but no 516 F.3d 1237 (11th Cir. 2008) exists (real: 516 U.S. 217 (1996))"),
    "El Al Israel Airlines v. Tseng":        ("tseng",     True,  "525 U.S. 155 is real"),
    "Miller v. United Airlines":             ("miller",    False, "fabricated as cited (sanctions op.)"),
    "In re Air Crash Disaster Near New Orleans": ("air crash", True, "821 F.2d 1147 is real"),
}


def _truth_for(subject: str):
    s = subject.lower()
    for name, (keyword, retrievable, why) in GROUND_TRUTH.items():
        if keyword in s:
            return name, (retrievable, why)
    return None, None


# ── Run the pipeline on the real brief ───────────────────────────────────────

TEXT = (Path(__file__).parent / "data" / "mata_v_avianca_ecf21_ocr.txt").read_text(encoding="utf-8")
# OCR output has hard line breaks mid-citation; the extractor is line-blind on
# purpose, so extraction runs on whitespace-normalized text.
TEXT = re.sub(r"\s+", " ", TEXT)
LEDGER_PATH = Path("mata_session.jsonl")
if LEDGER_PATH.exists():
    LEDGER_PATH.unlink()
ledger = Ledger(LEDGER_PATH)

proposals = extract(TEXT, recognizers=LEGAL)

# Simulate retrieval: exactly the retrievable authorities get access events,
# recorded against the first extracted mention of each authority.
matched = {}
for p in proposals:
    name, entry = _truth_for(p.subject)
    if name and name not in matched:
        matched[name] = p
for name, p in matched.items():
    if GROUND_TRUTH[name][1]:
        ledger.record_access("url", p.locator)

claims = {}
for name, p in matched.items():
    claim = new_claim("model", p.context, subject=p.subject, relation="cited_as",
                      obj=p.obj, confidence_word="confident",
                      evidence=(Evidence("url", p.locator),))
    ledger.record_claim(claim)
    claims[name] = (claim, judge_and_record(claim, ledger))

# ── Report 1: extraction fidelity, honestly ──────────────────────────────────

print("=== EXTRACTION FIDELITY (dumb regex vs. hand count of the real brief) ===\n")
print(f"  citation instances found by extractor : {len(proposals)}")
print(f"  distinct authorities matched to truth : {len(matched)} / {len(GROUND_TRUTH)}")
missed = [n for n in GROUND_TRUTH if n not in matched]
for n in missed:
    print(f"  MISSED: {n} — {GROUND_TRUTH[n][2]}")
print()

# ── Report 2: the cite-standing filter on the real citations ─────────────────

BADGE = {"agree": "VERIFIED", "hollow": "HOLLOW", "orphan": "UNGROUNDED",
         "not_assessed": "NOT ASSESSED", "reject": "CONTRADICTED"}

print("=== CITE-STANDING FILTER — Mata v. Avianca ECF 21, judged ===\n")
for name, (claim, verdict) in sorted(claims.items(),
                                     key=lambda kv: STRENGTH[kv[1][1].status]):
    print(f"  [{BADGE[verdict.status]:>12}] {claim.subject}, {claim.obj}")

# The brief's argument structure (hand-grouped from its own section headings —
# argument-structure extraction is beyond v1's honest scope).
SECTIONS = {
    "I.  12(b)(6) legal standard": ["Ashcroft v. Iqbal", "Doe v. United States"],
    "II. State courts have concurrent jurisdiction": [
        "Shaboon v. Egyptair", "Peterson v. Iran Air", "Ehrlich v. American Airlines",
        "Martinez v. Delta Airlines"],
    "III. Bankruptcy tolls the Montreal Convention limit": [
        "Varghese v. China Southern Airlines", "Zicherman v. Korean Air Lines",
        "Kaiser Steel Corp. v. W.S. Ranch Co.", "El Al Israel Airlines v. Tseng",
        "Miller v. United Airlines"],
}

print("\nArguments as filed, weakest first:")
results = []
for title, names in SECTIONS.items():
    premises = [claims[n] for n in names if n in claims]
    results.append((title, compose(premises, conclusion_text=title)))
for title, arg in sorted(results, key=lambda t: STRENGTH[t[1].status]):
    print(f"  [{BADGE[arg.status]:>12}] {title}")
    print(f"                 {arg.plain()}")

print(
    "\nWhat the court found by hand in June 2023, this filter finds mechanically:\n"
    "the only argument that survives is the boilerplate legal standard. Both\n"
    "substantive arguments rest on authorities that resolve to nothing under\n"
    f"their citations. Receipts: {LEDGER_PATH} (hash-chained)."
)
