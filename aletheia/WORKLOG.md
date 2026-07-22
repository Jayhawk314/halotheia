# WORKLOG — audit working copy

*Statuses are updated as work happens. Nothing is marked done that isn't verified.
Convention: `VERIFIED` (test or hand-run confirms), `BUILT` (exists, partially exercised),
`DEFERRED` (deliberate, with reason), `OPEN` (not started).*

## P0 — Grammar + spine (2026-07-17)

| Item | Status | Evidence |
|---|---|---|
| `GRAMMAR.md` written before any code | VERIFIED | Committed in this repo; every module cites its sections. |
| `claims.py` — typed claims, frozen, no tier self-promotion | VERIFIED | `test_judge.py`, `test_algebra.py` exercise all kinds. |
| `evidence.py` — pointers + sha256 helper | VERIFIED | Resolution paths covered in `test_judge.py`. |
| `ledger.py` — append-only JSONL, replay, ONE DOOR | VERIFIED | `test_one_door.py`: 10 tests incl. forged/stale verdict refusal and replay. |
| `judge.py` — deterministic gate, 5 rules, precedence | VERIFIED | `test_judge.py`: 14 tests, every rule positive + negative. |
| `algebra.py` — quantale, annihilator, nesting, assumptions | VERIFIED | `test_algebra.py`: 13 tests incl. associativity, absorption at depth, no-averaging. |
| `coherence.py` — (subject, relation) sheaf check v1 | VERIFIED | `test_coherence.py`: 6 tests incl. cross-speaker. |
| Soul test (`test_origin_story.py`) | VERIFIED | 4 tests: not_assessed by construction, confident wording can't upgrade, composite inherits, access is the only cure. |
| Hand-run demo: HOLLOW poisons a composed conclusion | VERIFIED | `python demo.py` — run 2026-07-17, output correct, ledger written. |
| Full suite | VERIFIED | `python -m unittest discover -s tests` → 48 tests, all pass, stdlib only. |
| Core LOC budget (≤ ~2,500) | VERIFIED | 683 LOC in `aletheia/` after P0. |

### Deliberate deviations from HANDOFF.md (for James's review)

1. **MiniGraph port DEFERRED.** The handoff lists noesis `MiniGraph` as a P0-era port, but
   no v1 judge rule needs a path query — committed memory as an indexed dict covers rules
   1 and 4. Porting it now would be code nothing calls (anti-bloat contract wins over the
   port table). Recorded in GRAMMAR.md §10; port it the day a rule needs a path.
2. **`demo.py` added at repo root.** Not in the handoff file map, but P0's definition of
   done requires a hand-run demo; 60 lines, uses only the public API.
3. **Commit re-judges.** The one door doesn't just require a recorded AGREE verdict — it
   re-runs the deterministic judge and refuses if the verdict doesn't reproduce (forged or
   stale verdicts bounce). Stronger than the handoff's minimum; tested.
4. **Tier `unjudged` added** to the tier vocabulary as the pre-verdict state, so claims
   never carry a meaningful-looking tier before the judge speaks. Speakers can self-demote
   (`screening`/`simulated`) but never self-promote.
5. **`EXPLAINER.md` added (2026-07-17), breaching the four-doc cap** — written at James's
   explicit request (live word overrides the handoff): a plain-English account of what the
   tool does and a critical assessment of its value, with its own claims marked
   [verified]/[hollow]. If the cap should hold, this is the doc to fold into README.md.

### Known limits (honest, not hidden)

- Judge REJECT/HOLLOW linkage compares normalized strings on (subject, relation); no
  aliasing ("config.py" vs "core/config.py" don't match). Extraction (P2) owns
  normalization; until then explicit claim entry keeps subjects consistent.
- `Verdict.plain()` for REJECT leans on the reason string rather than structured fields.
  Fine for P0; receipts.py (P1) should carry structured subject/object.
- Python's dynamism means the "one door" is enforced by discipline + reproduction-check +
  tests, not by the language. The re-judge on commit is what makes forgery pointless.

## P0.1 — noesi-cpa cross-pollination + law vertical experiment (2026-07-17)

| Item | Status | Evidence |
|---|---|---|
| Reviewed noesi-cpa for overlap | VERIFIED | Read README, CLAUDE.md, trail.py, mcp/tools.py. Finding: it applies the same honesty philosophy to *books*, not to *speech*; complementary, not duplicative. Its MCP surface is where aletheia P1 should sit (judge the agent's narration of audit runs against its actual tool calls). |
| Ledger hardened into a hash chain | VERIFIED | Ported from `noesi-cpa/noesis/audit/trail.py`; alteration/insertion/deletion/reordering detected and located on replay; 2 new tests; 50 pass. Closes part of the "append-only by discipline" known limit. |
| Law vertical experiment (`examples/law_cite_check.py`) | VERIFIED | Cite-standing filter on the public API only, zero core legal logic. Ranks a draft brief's arguments weakest-first: unretrieved authority → NOT ASSESSED annihilates its argument; misquoted-after-retrieval renders as stale (distinct wording); analysis with no receipt → HOLLOW; verified authority + client-date assumption → conditional VERIFIED at 0.81. Hand-run 2026-07-17. |
| `plain()` stale/never-opened distinction | VERIFIED | The law demo exposed that both rendered as "never opened"; fixed in judge.py, suite green. |

Experiment's honest residue: the filter only judged citations because the demo *told* it
the citations (explicit claims). For real lawyers this hinges on P2 extraction of
citation strings from prose — which for legal text is actually easier than general
extraction (citations are highly patterned), a point in the vertical's favor.

## P0.2 — extractor v1 on a real brief (2026-07-17)

James's directive: "try the extractor on a real brief." Target chosen: the real thing —
Mata v. Avianca ECF 21 (the 2023 affirmation with six ChatGPT-fabricated citations that
led to sanctions, 678 F. Supp. 3d 443).

| Item | Status | Evidence |
|---|---|---|
| `extractor.py` (core, domain-free, proposer-only) | VERIFIED | Regex recognizers → Proposals (no verdict, no standing); `to_claim()` output still faces the judge. 4 tests; suite = 54 passing. Core now 788 LOC of 2,500. |
| Real brief acquired | VERIFIED | ECF 21 fetched from CourtListener RECAP; scanned PDF (no text layer); OCR'd via Windows built-in OCR at 200dpi. Fixture with provenance header: `examples/data/mata_v_avianca_ecf21_ocr.txt`. OCR noise preserved on purpose. |
| Extraction fidelity, measured honestly | VERIFIED | 12/13 authorities recovered from noisy OCR (92%). The miss: "In re Air Crash Disaster" — no "v." pattern; v1 doesn't do In-re style. Logged, not hidden. |
| Filter reproduces the historical outcome | VERIFIED | All 6 fabricated cases → NOT ASSESSED; Zicherman (real name, nonexistent 11th Cir. cite) and Ehrlich (wrong reporter) also NOT ASSESSED; the 4 genuine authorities → VERIFIED. Both substantive arguments annihilate to confidence 0; only the 12(b)(6) boilerplate survives — which is what the court found by hand in June 2023. |

Bugs the experiment caught (fixed same session):
1. Citations spanning OCR line breaks never matched (regex char class is line-blind);
   fixed by whitespace-normalizing input in the example.
2. The demo's fuzzy ground-truth matcher keyed on the plaintiff's last word, so
   "Airlines" matched everything — which recorded an access for a FABRICATED case and
   rendered it VERIFIED. Worst-possible failure class for this tool; replaced with
   hand-picked unique keywords. Lesson for P2 core: entity aliasing/matching is the
   dangerous surface, not the regex.

Honest residue: "retrieval" was simulated from the sanctions opinion's ground truth, not
performed live against a caselaw API; extracted subjects are cosmetically glommed
("Warsaw Convention. Miller v. …"); In-re citations unhandled. All acceptable for v1.

## P0.3 — aletheia-law: the real product pipeline (2026-07-17)

James: "let's make that happen." Built `verticals/law/` — the four replacements from the
honest-value assessment, live against the real world.

| Item | Status | Evidence |
|---|---|---|
| `verticals/` package (domain code ON core, never IN it) | VERIFIED | Core untouched except +3 LOC `Ledger.chain_head()`. |
| eyecite replaces the toy regex | VERIFIED | `citations.py`; parallel-cite merging; quote attribution. Optional dep, vertical-only. |
| Live CourtListener retrieval | VERIFIED | `retrieval.py`, stdlib urllib, injectable transport, retry/backoff (a live 429 and a socket timeout forced both). Anonymous tier: existence. Token tier (`ALETHEIA_COURTLISTENER_TOKEN`): opinion text for quote checks. Verified against the real API 2026-07-17. |
| Quote verification | VERIFIED (offline) | Normalized containment against retrieved text; fabricated-quote and no-token refusal paths covered by fake-transport tests. Live quote check awaits a token (free account). |
| Certificate of Citation Verification | VERIFIED | `certificate.py` — .txt + .json sealed to the ledger chain head, SCOPE block stating what it does NOT certify. Sample output committed at `examples/data/mata_citecert.*`. |
| Full pipeline on the real Mata brief, live | VERIFIED | All 6 fabricated authorities NOT ASSESSED; 3 caught as "citation resolves to a DIFFERENT case" (Shaboon→Brannen, Peterson→ISS Marine, Ehrlich→State v. Nevius); document standing annihilates. 64 tests pass (network never touched by tests). |

Two live-run catches that became design rules:
1. **Fail-closed on unconfirmable resolutions.** Parallel-reporter collisions handed back
   wrong cases (391 U.S. 593 → an SEC case; 119 S. Ct. 662 → a cert denial) and the
   fail-open rule stamped them VERIFIED. Now: no affirmative name agreement → no access
   event → NOT ASSESSED, "confirm manually".
2. **Party-by-party name matching.** Whole-name token overlap matched "Miller v. United
   Airlines" to "Dickey v. United States" on the token "united". Now plaintiff side must
   match plaintiff side AND defendant side defendant side.

Honest residue: OCR noise drags several REAL authorities into NOT ASSESSED (Kaiser,
Tseng, Air Crash) — fail-closed false alarms; a born-digital brief would parse cleanly.
Iqbal is NOT ASSESSED solely because its quote is uncheckable without a token — the
annihilator being the annihilator. Short cites/id./supra unresolved (v1 scope).
Deviations: new optional dep (eyecite); `verticals/` tree added outside the core budget.

## P1 — slip-on surface, first target noesi-cpa's MCP tools (2026-07-17)

James: "do whatever else needs to make it complete." Built in a session running in the
noesi-cpa repo, in parallel with the P0.3 law-vertical session working in this one —
statuses below are this session's own verifications; `ledger.py` is shared ground
(P0.3's `chain_head()` + P1's tier recording coexist, suite green over both).

| Item | Status | Evidence |
|---|---|---|
| `receipts.py` — structured receipt + plain rendering | VERIFIED | Built entirely from ledger events (rebuildable by anyone holding the file); carries structured subject/relation/object, closing the P0 known limit (renderers no longer parse reason prose). 3 tests. |
| `mcp_server.py` `Session` core | VERIFIED | record_access / claim / user_input / verdict / compose / receipt / commit / retract / status as dict-returning methods; every refusal returns as data (`{"ok": false, "refusal": …}`), never a crashed tool. 9 tests, stdlib only. |
| `wrap_module()` — tool calls become access events *by construction* | VERIFIED | Wraps any MCP tools module; the wrapper (not agent discipline) records each call as a `tool_call` access event and returns the result carrying its evidence handle. The origin-story gap closed for tool calls. |
| Live noesi-cpa integration | VERIFIED | Hand-run 2026-07-17 against real `noesis.mcp.tools` (all 9 audit tools wrapped): honest narration of `run_engagement` → AGREE, commits; "I ran the closure engine and everything reconciles" → NOT_ASSESSED, commit refused; a conclusion composed over both annihilates to confidence 0. |
| MCP transport | VERIFIED | JSON-RPC initialize + tools/list over stdio: 18 tools registered (9 aletheia + 9 wrapped noesi-cpa). Needs the optional `mcp` package (noesi-cpa's venv has it); core stays stdlib. |
| Wiring into a live Claude Code session | BUILT | Registered via `claude mcp add aletheia` (local scope, noesi-cpa project) — reports ✔ Connected; session ledger at `noesi-cpa/state/aletheia_session.jsonl` (gitignored live data). The definition-of-done's last clause — live judged claims and one receipt opened by James — awaits James's next noesi-cpa session. |
| Verdict events now record `tier` | VERIFIED | P0 gap: the tier was judged but never persisted, so replay lost it. LEDGER_SPEC updated; readers fall back to `unjudged` for pre-P1 ledgers (nothing stronger may be assumed — it was recorded nowhere). |
| Full suite | VERIFIED | 77 tests pass (64 from P0–P0.3 + 13 new), stdlib only. |

Deliberate deviations:
1. **`scoreboard()` MCP tool deferred** — the handoff lists it in mcp_server's tool set,
   but `scoreboard.py` is P3 and doesn't exist; registering a stub would be a tool that
   lies about what it does. Add it the day the module lands.
2. **Wired via `claude mcp add` (local scope), not a checked-in `.mcp.json`** — the
   command needs absolute machine paths (noesi-cpa's venv python, PYTHONPATH to this
   repo); checking those into the repo would break for anyone else. The registration
   command is in README.

### Process error, stated plainly (P0.3 session, 2026-07-17)

While committing the law vertical, the P0.3 session ran `git add -A` and swept in four
files it had never opened (`mcp_server.py`, `receipts.py`, their tests — this parallel
session's work), committing them blind under its own message. That is the origin-story
sin applied to git. Corrected the same hour: commit split (`958b953` mine, `274702b`
the P1 files, attributed and reviewed-after-the-fact), full 77-test suite verified over
the union. Rule adopted: **never `git add -A` in a shared tree — stage by explicit
path, and read any file that appears in `git status` unexpectedly before it rides a
commit.**

### P0.3 close-out: token tier live (2026-07-17)

James supplied a CourtListener API token (stored as user env var
`ALETHEIA_COURTLISTENER_TOKEN`; never in the repo). Full-tier rerun on the real Mata
brief: Iqbal now fully VERIFIED — existence, party-by-party name match, and its
"threadbare recitals of the elements" quotation confirmed present in the retrieved
86,593-char opinion text. The six fabricated authorities remain NOT ASSESSED. Sample
certificate in `examples/data/` regenerated at the full tier.

### P1 wiring decoupled from noesi-cpa (2026-07-17, James's call)

James: the two projects don't need stringing together. Removed the noesi-cpa-scoped
registration (which ran from noesi-cpa's venv and wrapped its audit tools); registered
aletheia **standalone** in this repo instead (system python, `sessions/` ledger,
gitignored) — `claude mcp list` reports Connected; stdio smoke test shows exactly the
9 aletheia tools, nothing wrapped. `wrap_module()` remains in the codebase as an
opt-in feature; the live noesi-cpa integration test in the P1 table above remains
valid as evidence the wrapper works. Leftover live ledger at
`noesi-cpa/state/aletheia_session.jsonl` left in place (it's data, and gitignored
there); delete at will.

## P1.1 — lawyer-product hardening: exact lookup, batching, quieter quotes (2026-07-17)

Fresh audit found the live certificate was fail-closed but too noisy: the anonymous
search endpoint returned relevance-ranked collisions, and the client accepted the first
hit before applying party-name checks. Real authorities were therefore sent to manual
review for the wrong reason. Safe is necessary; safe and routinely ignorable is not a
product.

| Item | Status | Evidence |
|---|---|---|
| Dedicated CourtListener citation-verification API | VERIFIED | Authenticated runs now use `/api/rest/v4/citation-lookup/`, the provider's exact endpoint built for hallucination checking, instead of treating search rank as citation identity. |
| One batch per document | VERIFIED | All full citations go in one POST. The first per-citation live attempt hit rate limits and was terminated after more than five minutes; the batched live rerun completed and produced a certificate. Offline test asserts exactly one lookup call for a two-citation brief. |
| Candidate and parallel-cite selection | VERIFIED | Multiple exact matches prefer affirmative party-name agreement; a wrong first parallel cite no longer prevents a later matching parallel cite from resolving. |
| Quote-attribution blast radius reduced | VERIFIED | A quote more than 500 characters after a citation is no longer silently attributed to it; regression test added. This is still a proximity heuristic, not semantic attribution. |
| Action-oriented certificate | VERIFIED | Non-passing authorities now produce a plain-language REVIEW QUEUE telling the filer what remains: correct a cite, reconcile a different case, confirm a name, or check a quote. |
| Live Mata rerun | VERIFIED | All six fabricated authorities remain NOT ASSESSED. Iqbal verifies with its quote. Several genuine authorities still require manual review because the OCR loses case names or CourtListener lacks the citation; those false alarms remain the principal product gap. |
| Full offline suite | VERIFIED | 81 tests pass; no network calls in tests. |

Honest residue: exact lookup fixes search collisions, not database coverage or damaged OCR.
Quote attribution remains intentionally conservative and heuristic. A lawyer-grade release
still needs born-digital brief evaluation, explicit extraction/coverage metrics, and an
honest policy for citations found outside CourtListener's collection.

## Next

- P1 close-out: one receipt opened by James in a live session (the remaining
  definition-of-done clause).
- P2 extraction is already underway ahead of schedule via the law vertical (eyecite);
  general-prose extraction and entity aliasing remain the dangerous open surface.
- P3 scoreboard: survival rates across ≥5 real sessions; then the `scoreboard()` tool.

## P2.1 — born-digital legal brief benchmark (2026-07-18)

James approved the measured-product phase: extraction recall, false verification,
manual-review rate, quote precision, and time saved. The benchmark lives in
`benchmarks/law/` with a runnable harness at `scripts/benchmark_law.py`.

| Measure | Result | Verdict |
|---|---:|---|
| Corpus | 5 official, born-digital Supreme Court/DOJ briefs; PDFs external, URLs + sha256 pinned | VERIFIED |
| Curated sentinel extraction | 41/41 | PASS as regression evidence only; selected after document inspection, so not an unbiased recall estimate |
| Full Table-of-Authorities proxy | 184/185 = 99.46% | PASS threshold (≥99%); same parser transcribes TOA, so explicitly a proxy |
| Natural citation standing | 127/199 AGREE; 72/199 manual review | FAIL: 36.18% review rate exceeds 15% product gate; per-brief range 21.43%–66.67% |
| Adversarial wrong-page mutations | 39/39 unique mutations parsed; 0 falsely VERIFIED | PASS on this small mutation set |
| Live citation runtime | 340.158 seconds | FAIL: exceeds 60-second background-check gate and is unusable inline |
| Quote-attribution precision | not measured | OPEN: needs independent human labels |
| Human time saved | not measured | OPEN: runtime is not time saved; needs a lawyer baseline |
| Product ready | **NO** | Only extraction and small-set false-verification gates pass |

Defects exposed and fixed during the run:
1. PDF printed page labels could split a cross-page case name/citation. Shared
   `join_pdf_pages()` now removes a leading bare page label before joining.
2. One huge exact-lookup response caused repeated 45-second timeouts; bounded batches
   are now 10 citations and exact results cache across documents.
3. The first adversarial report said 41 intended / 34 parsed. Two were duplicate
   citations across briefs; five distinct neighboring cases were wrongly merged as
   parallel citations. Parallel grouping now inspects the intervening text rather than
   inherited name metadata. Correct denominator and result: 39/39, zero false verifies.

The remaining TOA proxy miss is real and preserved: a footnote citation begins at the
bottom of one page, while PDF extraction places its reporter continuation after the
main text of the next page. Fixing that safely needs layout-aware footnote ordering.

## P2.2 — conservative name and citation identity hardening (2026-07-20)

The handoff's eight true-match and seven dangerous-collision fixtures are now permanent
tests. `names_agree()` expands only observed Bluebook abbreviations, permits party
reversal, and allows a one-edit difference only on distinctive party tokens. Nearby
unnamed reporter citations may borrow a caption only within 240 characters; parsed
eyecite names remain authoritative. PDF line-end hyphenation is repaired in the caption
only (`Web-\nster` -> `Webster`).

The live mutation run exposed a separate identity failure: CourtListener resolves an
interior reporter page to the correct opinion (`508 U.S. 130` -> the opinion whose
canonical start is `508 U.S. 129`). The exact lookup now carries cluster canonical
citations and refuses that as a verified citation. This is tested with a fake transport;
the seven handoff collision fixtures remain non-verified, and the interrupted follow-up
live mutation rerun is deliberately not called a pass.

| Measure | Before | After | Evidence |
|---|---:|---:|---|
| Corpus review rate (199 authorities) | 24.1% (48) | 14.6% (29) | cached halotheia `law_scoreboard --fallback --name-year` |
| Full local suite | 96 tests | 98 tests | `python -m unittest discover -s tests` |
| Canonical-page false-positive regression | 2 observed | locally refused | `test_interior_reporter_page_is_not_a_canonical_citation` |

Quote precision and human time saved remain unmeasured. The cached corpus clears the
15% review gate, but the live provider benchmark remains too slow for inline use and
must run as a background/cacheable operation.
