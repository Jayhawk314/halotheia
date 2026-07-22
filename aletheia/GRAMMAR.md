# ALETHEIA GRAMMAR — v1

*The claim-typing grammar. This is the make-or-break design doc: every module implements
exactly what is written here, and nothing here is implemented differently in code. If code
and grammar disagree, the grammar wins and the code is a bug.*

**Thesis: a grammar in which unverified claims cannot sound verified.**

---

## 1. Utterances become Claims

Every assertion-bearing utterance — from the **model** or the **user** — is typed into a
`Claim` object. Both black boxes get clarity, not just one.

### Claim fields

| Field | Type | Meaning |
|---|---|---|
| `id` | str | `cl-` + 12 hex chars. Unique in the session. |
| `speaker` | `model` \| `user` | Who asserted it. |
| `text` | str | The plain-language claim as spoken. |
| `kind` | see §2 | What sort of speech act this is. |
| `subject` | str \| None | Optional structured triple: what the claim is about. |
| `relation` | str \| None | The predicate (e.g. `implements`, `equals`, `causes`). |
| `obj` | str \| None | The value/object of the predicate. |
| `tier` | see §6 | Provenance tier. Assigned by the judge, never by the speaker. |
| `confidence_word` | str | The hedging word actually used (§3). |
| `confidence_value` | float | Numeric stake in [0,1], from the word table or explicit. |
| `evidence` | tuple[Evidence] | Pointers to what allegedly backs this (§4). May be empty. |
| `parents` | tuple[str] | Claim ids this claim is composed from (§7). |
| `timestamp` | str | UTC ISO-8601, assigned at creation. |

Claims are **frozen** dataclasses: immutable from birth. Correction happens by making a new
claim, never by editing an old one.

## 2. Kinds — the speech-act types

| Kind | Judged? | Notes |
|---|---|---|
| `assertion` | **yes** | A statement about the world. The only kind that receives a verdict. |
| `question` | no | Recorded for context. Cannot be a premise. |
| `assumption` | no | A premise granted without evidence. May be composed (§7) — it decays confidence and marks the conclusion *conditional*, and can never raise a conclusion's standing. |
| `constraint` | no | A user-declared requirement ("budget ≤ $500"). Treated like `assumption` in composition; participates in coherence (§8). |
| `preference` | no | User taste/priority. Context only. Cannot be a premise. |

Non-assertion kinds have standing **declared**: they are recorded in the ledger, they are
real session context, but they are never *verified* and never pretend to be.

## 3. Confidence words

The speaker's hedge word is captured verbatim and mapped to a v1 prior. These priors are
placeholders: the scoreboard (Phase 3) replaces them with each speaker's **measured survival
rate per word** — honesty as a track record, not a promise.

| Word (canonical) | Also accepts | v1 value |
|---|---|---|
| `certain` | definitely, clearly | 0.97 |
| `confident` | high confidence | 0.90 |
| `likely` | probably | 0.75 |
| `plausible` | possibly, may | 0.55 |
| `uncertain` | unsure | 0.40 |
| `unlikely` | doubtful | 0.20 |
| `speculative` | guess | 0.10 |
| `unstated` | *(no hedge given)* | 0.50 |

An explicit `confidence_value` overrides the table, but the word is still recorded — the
gap between a speaker's words and their stated numbers is itself data.

## 4. Evidence pointers

An `Evidence` object points at something that allegedly backs a claim:

| Field | Meaning |
|---|---|
| `kind` | `file` \| `command` \| `url` \| `tool_call` \| `committed_claim` |
| `locator` | Path, command line, URL, tool-call id, or claim id. |
| `content_hash` | Optional `sha256:` hex of the content the claimant saw. |
| `access_event_id` | Optional id of the ledger access event this points at. |

**Resolution rule.** Evidence *resolves* iff the session ledger contains a matching access
event (§5) for its `kind` + `locator`, **and**, when both the evidence and the access event
carry a `content_hash`, the hashes match. A hash mismatch means the artifact changed since
it was read: the evidence is *stale* and does **not** resolve. `committed_claim` evidence
resolves iff the referenced claim id is in committed memory.

Evidence that names an artifact (`file`/`command`/`url`/`tool_call`) with **no** matching
access event is an **unaccessed reference** — the origin-story failure, and the single most
important thing this grammar detects.

## 5. The ledger — one door

The session ledger is an **append-only JSONL** file (schema in `LEDGER_SPEC.md`) recording:

- **access events** — every file read, command run, URL fetch, tool call;
- **claims** — every typed utterance;
- **verdicts** — every judge decision;
- **commits, expiries, flags**.

**One door:** nothing enters *committed memory* except `ledger.commit(claim, verdict)`.
Commit refuses unless (a) the claim and verdict are already recorded, (b) the verdict is
for this claim, (c) the verdict status is `AGREE`, and (d) **re-running the judge now
reproduces that verdict**. Because the judge is deterministic, verdicts are reproducible;
a forged or stale verdict fails reproduction and the door stays shut. Unjudged claims are
`expire()`d — they never silently become context.

## 6. Verdicts and tiers

The judge is a **pure deterministic gate**: no LLM, no network, no randomness. Rules fire
in strict precedence order; the first that applies wins, and the receipt names the rule.

| Precedence | Verdict | Rule (v1) |
|---|---|---|
| 1 | `REJECT` | The claim's `(subject, relation)` matches a committed claim and the objects disagree (§8 tolerance for numerics, normalized inequality for strings). |
| 2 | `NOT_ASSESSED` | Any evidence is an unaccessed reference (§4) — including the stale-hash case. One unread citation poisons the whole claim; mixed evidence does not average. |
| 3 | `AGREE` | At least one evidence pointer resolves. |
| 4 | `HOLLOW` | No evidence, but the claim connects to committed memory (shared subject/object, or a parent is committed). Well-formed, fluent, connected — and **nothing was actually checked**. The flagship verdict. |
| 5 | `ORPHAN` | None of the above: no evidence, no connection to anything established. |

Verdict source: KOMPOSOS-V `cog/schema.py` (`VerificationStatus`) and `cog/engine.py`
(`check_claim`), stripped of the Category/tier machinery.

### Provenance tiers

Assigned by the judge/algebra, never self-declared
(vocabulary ported from `komposos-enrich/streamlit_app.py::_provenance_badge`):

| Tier | Meaning here |
|---|---|
| `measured` | Direct evidence receipt from this session (an `AGREE` on file/command/url/tool evidence). |
| `derived` | Composed from measured claims via the algebra (§7). |
| `screening` | Marked by the speaker as a coarse filter pass; never presented as measured. |
| `simulated` | Explicitly hypothetical/illustrative; never presented as observation. |
| `not_assessed` | Referenced but never opened/run in this session. |

## 7. Composition — the confidence algebra

The algebra is a **quantale with an annihilator** on the carrier
(status, confidence ∈ [0,1]):

- **Confidence composes multiplicatively.** A chain of AGREE premises with stakes p and q
  yields a conclusion at p·q. Confidence can only decay through composition, never grow.
- **Status order** (strong → weak): `AGREE` > `HOLLOW` > `ORPHAN` > `NOT_ASSESSED` > `REJECT`.
  A composite's status is the **minimum** over its assertion premises — it can never render
  stronger than its weakest load-bearing premise.
- **Annihilators:** `HOLLOW`, `ORPHAN`, `NOT_ASSESSED`, `REJECT`. Any annihilator premise
  forces composite confidence to **0** and the composite status to the weakest premise's
  status. Vetoes survive composition at any depth and are never averaged away.
  (MOF pore-veto lesson, CHEM.)
- **Assumptions/constraints as premises:** allowed. They multiply in their declared
  confidence, mark the conclusion **conditional** (the receipt says on how many and which),
  and can never raise status. A conclusion built *only* on assumptions is `HOLLOW` — fluent,
  connected, receipt-free.
- **Questions and preferences can never be premises.** Composing them is an error, not a 0.

Required algebraic properties (tested): associativity, order-invariance, monotone decay,
absorption (annihilators absorb at any nesting depth).

The composition result is a **rendering with a receipt**, not a verdict. To commit a
derived conclusion, it must be judged like any claim (with `committed_claim` evidence
pointing at its premises).

## 8. Coherence (session sheaf check, v1)

All claims in a session sharing `(subject, relation)` must agree on their objects:

- Numeric objects: relative disagreement ≤ **5%** tolerance.
- String objects: equality after case/whitespace normalization.

Disagreement flags **both** claims (a `flag` event in the ledger) — the check does not pick
a winner; it exposes that the session is incoherent at that point. This extends across
speakers: a model claim can be flagged against a user constraint and vice versa.

## 9. Rendering — plain language first

Every rendered status leads with plain words; the vocabulary above lives one click down in
receipts and docs. v1 templates:

- `AGREE` — "**Verified** — backed by N receipt(s) from this session."
- `HOLLOW` — "**Hollow** — connected to things we know, but nothing was actually checked. No receipt exists."
- `ORPHAN` — "**Ungrounded** — no evidence and no connection to anything established this session."
- `NOT_ASSESSED` — "**Not assessed** — refers to `{locator}`, which was never opened or run in this session."
- `REJECT` — "**Contradicted** — conflicts with an already-committed claim about `{subject}`."
- Conditional composites append: "Conditional on N assumption(s)."

No fancy language doing load-bearing work. That failure mode is what this tool hunts.

## 10. Explicitly not in v1

- No claim extraction from free text (Phase 2; claims are entered explicitly in P0/P1).
- No LLM anywhere in the judge path, ever (that one is not a phase — it is a law).
- No cross-session committed memory (session-scoped; scoreboard aggregates across sessions
  in Phase 3 without merging committed state).
- No graph path queries; committed memory is an indexed set, not yet a graph. The MiniGraph
  port waits until a rule actually needs a path.
