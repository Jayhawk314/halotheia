# ALETHEIA — Agent Handoff

*Written 2026-07-17 by the session that conceived this with James. You are the building agent.
Read this whole file before creating anything. Working name "aletheia" (Greek: disclosure);
James may rename — nothing may depend on the name.*

## What this is

A **model-agnostic clarity layer any LLM can slip on**: it types every assertion into a claim
object, judges each claim with a **deterministic, inspectable gate** (never another LLM), gives
conclusions a confidence algebra in which unverified premises mechanically decay and poison
downstream claims, and keeps a survival ledger that makes each model's honesty an *empirical,
per-domain record* instead of a vibe. It types the **user's** inputs too (assumptions,
constraints, questions) — both black boxes get clarity, not just one.

**The one-sentence thesis: a grammar in which unverified claims cannot sound verified.**

### Origin story (build this into the tests)

On 2026-07-17, the frontier model working with James reviewed CHEM UI pages **by filename,
without opening them**, and wrapped the assessments in confident prose. James caught it by hand.
This layer exists so that catch happens by construction: a claim referencing a file with no
read/run event in the session ledger **must** render as `not_assessed`, and any conclusion
composed from it inherits that status. `tests/test_origin_story.py` encodes exactly this
scenario and is the repo's soul. If that test ever gets deleted or weakened, the project has
lost its way.

## Design laws (non-negotiable, inherited from KOMPOSOS/noesis)

1. **Proposal and verification never mix.** LLMs (including you) may propose claims, parses,
   and candidate evidence. Only the deterministic judge issues verdicts. A proposer's output
   may never persist as a verdict. (KOMPOSOS-V ARCHITECTURE.md §1.)
2. **One door.** Nothing enters the session's committed memory except through
   `ledger.commit()`, which requires a judge verdict. No other code path writes committed
   state. (noesis `write_edge`.)
3. **Verdicts are COG's vocabulary:** `AGREE` (evidence resolves and supports), `ORPHAN`
   (no connection to session evidence or committed claims), `HOLLOW` (well-formed and
   connected, but no receipt behind it — the fluent-emptiness verdict; this is our flagship,
   no competing tool has it), `REJECT` (contradicts committed evidence). Plus the tier
   `not_assessed` for claims about artifacts with no access event.
4. **The algebra is a quantale with an annihilator.** Chained claims compose confidence
   multiplicatively (p·q); a `HOLLOW`/`ORPHAN`/`not_assessed` premise annihilates: the
   composite can never render stronger than its weakest load-bearing premise. Vetoes survive
   composition; they are never averaged away. (MOF pore-veto lesson, CHEM CLAUDE.md.)
5. **Every verdict leaves a receipt** the user can open: claim, evidence pointers, rule that
   fired, timestamp. Checkable without trusting the system. (noesis; KOMPOSOS-V FillResult.)
6. **Honesty is a survival rate, not a promise.** Per-proposer, per-domain, per-confidence-word
   outcome tracking. (noesis memory's per-proposer report.)
7. **Plain language.** User-facing output leads with plain words; category-theory vocabulary
   lives in comments and docs one click down. No fancy language doing load-bearing work —
   that failure mode is literally what this tool detects.

## Anti-bloat contract (this repo stays light forever)

- **stdlib only** for the core. Optional extras: `mcp` (server), `anthropic` (extractor
  proposer). No numpy, no pandas, no sqlite unless the ledger genuinely needs it (start JSONL).
- **Core budget: ≤ ~2,500 LOC** across `aletheia/`. If you're about to exceed it, cut scope,
  don't grow the budget.
- **Docs: exactly four** — `README.md`, `GRAMMAR.md`, `HANDOFF.md` (this file), `LEDGER_SPEC.md`.
  No launch playbooks, no commercialization docs, no investor evidence (owner's V1 lesson:
  this is a free offering; framing it commercially poisons expert outreach).
- **Port by rewriting minimal pieces, never by copying files wholesale.** Every ported concept
  gets a one-line attribution comment pointing at its source path.
- No " - Copy" folders, no zips, no scratch PDFs. `.gitignore` from day one; commit early.

## What to PORT (rewrite small, attribute source)

| Concept | Source | Take only |
|---|---|---|
| Verdict engine + claim currency | `C:\Users\JAMES\github\KOMPOSOS-V-base\cog\` (`schema.py` CogClaim, `engine.py` check_claim) | The verdict decision structure and vocabulary. Strip the full Category dependency. |
| Light graph substrate | `C:\Users\JAMES\github\noesi-base\noesis\graphstore.py` (MiniGraph) | Minimal in-memory graph for session claims/evidence links. Do NOT port the SQLite Category. |
| Receipt shape | `C:\Users\JAMES\github\KOMPOSOS-V-base\core\loop.py` (FillResult) + noesis memory plugin | Field list only: per-claim receipt with every gate's output. |
| Calibration curve | `C:\Users\JAMES\github\KOMPOSOS-IV-CHEM\oracle\compatibility_calibration.py` | The dependency-free monotonic (x,y) breakpoint interpolation. Used by scoreboard v3. |
| Provenance tiers | `C:\Users\JAMES\github\komposos-enrich\streamlit_app.py` (`_provenance_badge`) | The tier vocabulary: measured / derived / screening / simulated / not_assessed. |
| MDL honesty gain | `C:\Users\JAMES\github\KOMPOSOS-V-base\operadum\pronoia\` | ONLY if separable in <150 LOC; otherwise stub and defer to Phase 4. |

Explicitly **do not port**: uxok hosting/the living loop (Phase 5+ maybe), embeddings, oracle
strategies, ZFC engine (dual-engine check is Phase 4+), any domain bridge, any Streamlit UI.

## What to BUILD NEW

```
aletheia/
  __init__.py
  claims.py        # Claim dataclass: id, speaker(model|user), text, kind(assertion|question|
                   #   assumption|constraint|preference), subject/relation/object (optional),
                   #   tier, confidence_word, confidence_value, evidence[], parents[] (for
                   #   composition chains), timestamp. Frozen after commit.
  evidence.py      # Evidence pointer: kind(file|command|url|tool_call|committed_claim),
                   #   locator, content_hash, access_event_id. Resolvable = the access event
                   #   exists in this session's ledger.
  ledger.py        # Append-only JSONL session ledger. Records access events (file reads,
                   #   command runs, tool calls) AND claims AND verdicts. commit() is the ONE
                   #   DOOR — requires a Verdict. Also expire(): unjudged claims never become
                   #   committed context.
  judge.py         # THE DETERMINISTIC GATE. Pure functions, no LLM, no network.
                   #   Rules v1: evidence resolves+hash matches → AGREE; claim references
                   #   artifact with no access event → not_assessed; no evidence and no link
                   #   to committed claims → ORPHAN; linked but receipt-free → HOLLOW;
                   #   contradicts a committed claim on same (subject,relation) → REJECT.
  algebra.py       # compose(claims) → derived confidence via quantale product; annihilator
                   #   propagation; a chain's rendered status = min over load-bearing premises.
  coherence.py     # Session sheaf check v1: all claims sharing (subject, relation) must agree
                   #   within tolerance across the whole session; disagreement → flag both.
  receipts.py      # Receipt build/render (plain-language first, JSON alongside).
  scoreboard.py    # Survival rates per proposer/domain/confidence-word; falsifiable self-test
                   #   like noesis scoreboard (expected PASS values in-repo).
  extractor.py     # Claim extraction. v1: deliberately dumb — explicit markers + regex for
                   #   numbers/paths/comparatives. LLM-assisted parse is OPTIONAL and its
                   #   parses are themselves proposals logged to the ledger (never trusted).
  mcp_server.py    # MCP tools: record_access(), claim(), user_input(), verdict(), compose(),
                   #   receipt(), scoreboard(), retract(). This is the slip-on surface.
tests/
  test_origin_story.py   # THE soul test (see above).
  test_judge.py          # every verdict rule, positive and negative.
  test_algebra.py        # quantale decay, annihilator survives composition.
  test_one_door.py       # committed state unreachable except via commit(); expiry works.
  test_coherence.py      # cross-session contradiction caught.
  test_scoreboard.py     # survival math + falsifiable expected values.
README.md          # identity: free, open, honest-by-construction; the origin story; NOT a
                   #   fact-checker — a standing/grammar layer; no commercial framing.
GRAMMAR.md         # the claim-typing grammar spec — the make-or-break design doc. Write it
                   #   FIRST, before code.
LEDGER_SPEC.md     # JSONL event schema, versioned from v1.
```

## Phases (stop at the end of each; get James's read)

- **P0 — Grammar + spine.** Write `GRAMMAR.md`. Build claims/evidence/ledger/judge/algebra +
  all tests. No MCP, no extraction: claims entered explicitly. Definition of done: origin-story
  test passes; a hand-run demo shows a HOLLOW claim poisoning a composed conclusion.
- **P1 — Slip-on surface.** `mcp_server.py` + `user_input()` typing + receipts. Wire into a
  live Claude Code session via `.mcp.json`. Definition of done: a real session where the
  assistant's file-referencing claims are judged live and one receipt is opened by James.
- **P2 — Extraction.** Dumb extractor on real transcripts (there are two long Kulik-podcast
  transcripts and this project's own conversations to test against). Measure extraction
  fidelity honestly; log misses in the working copy. LLM-assisted parse behind a flag.
- **P3 — Scoreboard.** Survival ledger across ≥5 real sessions; first per-confidence-word
  calibration table. This is the first shareable artifact ("here is a model's actual track
  record in this repo").
- **P4 — Depth.** Coherence at scale, MDL honesty gain for explanations, dual-engine
  (structural + extensional) cross-check. Only if P1-P3 proved daily-useful.

## Context you need about the owner

James builds free tools; no commercialization framing anywhere. Plain language over polish —
polish concealing emptiness is the enemy this tool hunts. He works with an audit-working-copy
discipline: create `docs/AUDIT_WORKING_COPY.md` equivalent here early (a WORKLOG.md is fine),
update statuses as you go, never claim done what isn't verified. When you err, state the error
plainly, no cushioning. Related honest-infrastructure prior art to respect (not port):
`KOMPOSOS-IV-CHEM/audit/dataset_registry.json` (role-tracked benchmarks, forbids blind-claim
laundering) and `komposos-enrich/docs/AUDIT_WORKING_COPY.md` (the audit method).

Field context (2026-07): existing tools (HalluciGuard, Guardrails provenance validators,
AutoVerifier, NLI claim-checking) are all LLM-checks-LLM, factuality-only, one-directional,
no compositional semantics. Our differentiators: deterministic gate, the HOLLOW verdict,
quantale+annihilator composition, session sheaf coherence, actuarial per-model honesty ledger,
and user-side typing. Do not drift into building another RAG fact-checker.
