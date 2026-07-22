# The Possibility Manual

### A field guide to what a verification court can check

*Written alongside the code it describes. Every claim in Part II and the demos
in Parts III–IV were run; their output is quoted verbatim. The rest is mapped in
detail and marked clearly as reachable-but-not-yet-built.*

---

## Preface: what this machine is

This workspace contains a small, domain-agnostic **verification court**. You
hand it a claim — from an AI, a person, or a data pipeline — and it returns one
of three verdicts:

- **ACCEPT** — a real receipt backs the claim.
- **QUARANTINE** — nothing available backs it; a human should look.
- **REJECT** — it is contradicted by evidence or a prior commitment.

The court never lets an unverified thing wear the costume of a verified thing.
That is the entire value, and four properties are its source:

1. **It refuses instead of guessing.** "I couldn't check this" is a first-class
   answer; uncertainty is never rounded up to "yes."
2. **The judge is deterministic, not another AI.** The gate that decides is
   mechanical and inspectable, so it cannot hallucinate the way the thing it is
   checking can.
3. **Every decision is a receipt you can open** without trusting the system, and
   the receipts are tamper-evident (hash-chained SHA-256).
4. **Disagreement is kept as information,** not averaged away. When two checks
   conflict, that conflict is a signal.

The machine is featherweight. Measured, the court's own overhead — claim
creation, wiring, policy, and receipt hashing — is **~130 microseconds per
claim, ~7,700 claims/second, single-threaded, pure Python, zero dependencies.**
The only cost you ever pay beyond that is the specific check you asked for.

### The one honest boundary

The court does not tell you what is **true in the world.** It tells you what has
**standing**: whether a real check backed a claim in this context. Truth stays
with humans and evidence. That is not a weakness — it is why the machine is
trustworthy. It never overclaims.

### Anatomy (how a claim flows through)

```
 a claim  ->  the wiring runs relevant gates  ->  each gate emits a receipt
              (sequential / council /              (SUPPORT / CONTRADICT /
               adaptive / adversarial)              UNRESOLVED, with a native
                       |                            verdict never flattened away)
                       v
             the constitutional policy decides
             ACCEPT / QUARANTINE / REJECT
                       |
                       v
             a tamper-evident receipt is sealed;
             only ACCEPT enters durable memory
```

- A **claim** carries its text, an optional subject/relation/object, evidence,
  and which capabilities it needs checked.
- A **gate** wraps one real check and returns a receipt with a stance and the
  engine's own native verdict, preserved.
- A **wiring** decides which gates run and in what order — but *may never change
  what a receipt means*. Sequential stops at the first contradiction (cheap
  screening); council runs everything (full disagreement surface); adaptive
  escalates by cost only until the required checks are covered (the production
  default); adversarial runs advocate/skeptic/arbiter roles (red-teaming).
- The **policy** is conservative by construction: an explicit contradiction
  rejects; anything missing, degraded, refused, or merely uncertain quarantines;
  acceptance requires a real supporting receipt for every required capability.

### Two ways to wire it into an application

- **Inline gate** — nothing proceeds until the claim clears. Maximum safety,
  adds the check's latency. Use for irreversible or high-stakes actions.
- **Advisory annotator** — runs after the fact and labels claims; never blocks
  the user. Near-zero perceived friction. Use for honesty overlays on chat.

Same engine, two friction profiles. You choose per claim.

---

# Part II — Proven domains

Three domains are built, tested, and measured. They are the empirical proof that
the rest of this manual is reachable.

## Chapter 1 — The LLM honesty layer *(built · tested · MCP-ready)*

**The origin.** A frontier model reviewing a UI codebase assessed pages *by
filename, without opening them*, wrapped in confident prose. A human caught it by
hand. This layer makes that catch happen by construction.

**How it maps.** A session records what was actually accessed — files read,
commands run, tools called, URLs fetched — as hash-addressed access events. Then
every claim is judged:

| the model says… | the court finds… | verdict |
|---|---|---|
| a fact about a file it read | GROUNDED | accept |
| a fact about a file it never opened | HOLLOW | quarantine |
| a conclusion built on an unaccepted premise | INHERITS_HOLLOW | quarantine |
| a fact that contradicts one it already committed | CONFLICT | reject |

**It runs. Verbatim output:**

```
A model reviews a UI codebase.

claims login.tsx works (never opened it):        -> QUARANTINE  (grounding unresolved: HOLLOW)
same claim, after actually reading the file:     -> ACCEPT      (all required capabilities supported)
a sweeping conclusion built on an unread file:   -> QUARANTINE  (INHERITS_HOLLOW)
later contradicts its own committed claim:       -> REJECT      (CONFLICT)

ledger entries: 7   tamper-evident chain intact: True
```

**As an MCP server.** `examples/honesty_mcp_server.py` exposes four tools any
LLM can slip on — `record_access`, `assess`, `assess_and_commit`, `ledger` — the
core (`halotheia/honesty.py`) is pure stdlib and tested without the transport.
Because an LLM call already costs hundreds of milliseconds, the court's 130µs is
invisible: you can verify every claim in a response and the user never feels it.

**Direct uses of this exact core** (Part III expands each): agent action
guardrails, verified memory, RAG citation checks, AI coding-assistant honesty,
CI/CD gates.

## Chapter 2 — Legal citation verification *(built · tested · measured)*

**The problem.** AI-fabricated citations are already sanctioning lawyers. Every
authority in a brief should be checked against a real database, with a sealed
certificate.

**How it maps.** Each citation is a claim; tiered gates check it — a local cache
(tier 0), the citation database (tier 1), quote attribution (tier 2) — and party
name plus decision year confirm the match. Fail-closed: a citation that resolves
to a different case, or can't be confirmed, quarantines; it never reads as
verified.

**The measured arc**, on 199 citations from five hash-pinned Supreme Court/DOJ
briefs, with **zero false verifications throughout**:

| stage | human-review rate |
|---|---|
| baseline | 43.7% |
| fix rate-limiting | 36.7% |
| use the right query endpoint | 27.6% |
| name + decision-year confirmation | 24.1% |
| abbreviation-aware name matching | **14.6%** |

Almost none of that gain came from new data. The lesson generalizes: most
"missing" is bad querying, not absent evidence.

## Chapter 3 — Financial-statement audit *(built · tested)*

**How it maps.** An audit engine's findings become claims — *"this finding is a
reportable exception."* The court's verdicts reproduce an auditor's own
tri-partition: **ACCEPT = workpaper**, **QUARANTINE = research queue**, **REJECT
= dismissed.** A proved contradiction (recompute that doesn't reconcile) is a
reportable exception; a mere risk signal is a reason to look, never a reported
finding; a check the data can't support is an honest scope limitation.

**It runs**, on the reconstructed Apollo Shoes nine-cycle engagement (28 findings
across 8 cycles): **17 to workpaper, 8 to research, 0 dismissed**, identical
across all four wirings, **zero false clears**, 100% recall on proved exceptions.

**The safety metric** — a proved exception silently dismissed — is the audit
analog of law's zero false verifications, and it is zero.

---

# Part III — Direct applications of the honesty core

These need **no new domain engine** — they are the honesty/session-standing
pattern pointed at a new surface. Each is a short connector away.

## Agent action guardrails
Before an autonomous agent acts on a belief — "the payment cleared," "the file
exists," "the deploy succeeded" — the belief must have an access/execution
receipt. The court gates the *action*, not just the text. Inline wiring;
maximum safety on irreversible steps.

## Verified memory / self-auditing knowledge base
Only ACCEPT enters durable memory. An organization's "known truths" cannot
quietly fill with confident guesses, because a fact with no receipt never
commits — and a later contradiction is caught by the same consistency gate that
rejects a model contradicting itself. (This is literally the `commit` path in
`halotheia/honesty.py`.)

## RAG citation verification
Every claim a retrieval-augmented model makes with a citation gets the citation
actually checked against the source — the law chapter is this pattern with a
legal database; swap the database for your corpus.

## AI coding-assistant honesty
"I ran the tests and they pass" becomes checkable: a claim about code with no
execution receipt renders HOLLOW. "I refactored X" with no diff receipt does not
commit. The CI/CD gate is the same idea at merge time — the branch merges only
when claims about tests, coverage, and scans have receipts.

## Due diligence & documentation accuracy
Every assertion in a data room (M&A) or an internal doc is checked against the
underlying document; stale claims that no longer match reality are flagged. A
claim about a document nobody in the session opened is HOLLOW by construction.

---

# Part IV — New-engine domains

These need a **domain gate** — one adapter wrapping a real check — exactly as law
and audit did. To show that is cheap, here is a **brand-new domain wired into the
same court in about twenty lines**, run verbatim:

```
Supply-chain provenance on the same court:

  organic apples, full signed chain          -> ACCEPT
  chain with a missing processor handoff     -> REJECT
```

The gate simply checks each hop has a signed handoff; a broken link is a
contradiction. Every domain below is that shape: identify the deterministic
check, wrap it, let the court adjudicate.

## Healthcare & life sciences
- **Drug interaction / contraindication** — a prescribing claim quarantines if
  the safety check can't confirm it against the interaction database.
- **Clinical-trial data integrity** — result claims checked against source data
  before publication or submission.
- **Medical billing / coding audit** — the audit chapter's engine, on claims
  instead of ledgers; catches upcoding and phantom billing.
- **Evidence-based medicine** — a recommendation is SUPPORTED only when a real
  study backs it; the disagreement surface flags where studies conflict.

## Science, research, reproducibility
- **Reproducibility gate** — each claim in a paper linked to the data/code that
  supports it; unsupported claims flagged (the honesty pattern over an artifact
  repository).
- **Peer-review assist** — reviewers see which claims have standing and which are
  asserted.
- **Systematic review / meta-analysis** — every included finding's provenance
  verified; the dual-engine reading turns "study A yes, study B no" into the next
  question rather than a flattened average.

## Journalism & information integrity
- **Newsroom fact-checking** — claims verified against sources before
  publication, with a receipt trail.
- **Quote & image provenance** — did this person say this; is this image what it
  claims to be (the provenance gate above, on media chains of custody).
- **Misinformation triage** — separating checkably-false from unverified from
  confirmed, at scale, with an auditable basis.

## Supply chain & provenance *(demo above)*
- Product authenticity / anti-counterfeiting; food-safety and origin claims
  ("organic," "single-origin"); materials & safety certification across a bill of
  materials; conflict-minerals / responsible-sourcing compliance. All are
  chain-of-custody-closes-or-flags.

## Software & security
- **CI/CD verification gate**, **SBOM / dependency provenance**, **vulnerability
  triage** (proven-exploitable vs scanner noise), **security-audit evidence
  packages** for SOC 2 / ISO, **incident-response** claims each tied to log
  evidence.

## Finance beyond audit
- **Expense-report auditing**, **procurement / PO-to-payment integrity**,
  **SOX controls**, **insurance-claims adjudication**, **loan/mortgage
  underwriting**, **KYC / AML** (with a regulator-defensible trail), **ESG /
  carbon-accounting claims**, **crypto/DeFi transaction reconciliation**.

## Government & public sector
- **Benefits eligibility** (accepted only on verified evidence, with a fair
  auditable refusal when data is missing), **regulatory-filing review**,
  **public-procurement integrity**, **grant-compliance reporting**.

## Education
- **Citation & plagiarism integrity** (the law rigor on academic sources),
  **credential verification** (degrees/licenses checked, not assumed).

---

# Part V — Product shapes

- **An "epistemic firewall" API** — send claims, get accept/quarantine/reject
  with receipts. The universal form.
- **A slip-on honesty layer for any LLM** — the MCP server in Chapter 1; nothing
  to stand up, works in-process or as a sidecar.
- **A compliance-grade audit-trail service** — the tamper-evident ledger *is* the
  product for anyone who must *prove* what was verified.
- **A domain-verification kit** — the law/audit pattern packaged so a new domain
  is a new adapter, not a new system.
- **A disagreement engine** — for research and intelligence, where the value is
  *surfacing* where sources conflict, not resolving it.

---

# Part VI — The boundary and the ethic

- **Standing, not truth.** The court certifies that a check backed a claim here,
  not that the claim is true in the world. Sell it as exactly that and it never
  lies; oversell it and you have rebuilt the problem.
- **Refusal is a feature.** The most valuable output is often "I cannot check
  this because the data lacks Y." A tool that refuses honestly beats one that
  guesses confidently — that is the whole thesis.
- **Keep the gates deterministic.** Using an LLM as a checker reintroduces the
  cost and the fallibility you are trying to remove. Honesty-checking should be
  cheap lookups, not model-on-model.
- **Where the market is.** Everywhere people are drowning in confident,
  unverified assertions — which, in the age of generative AI, is rapidly becoming
  everywhere.

---

# Appendix — What is actually built and how to run it

| capability | status | run |
|---|---|---|
| LLM honesty core | built, 7 tests | `python -m pytest tests/test_honesty.py` |
| honesty MCP server | shipped · registered · ✔ Connected | `python -m halotheia.honesty_server --ledger sessions/honesty.jsonl` |
| honesty server over real stdio | tested end-to-end | `python -m pytest tests/test_honesty_server_live.py` |
| legal citations | built, measured 14.6% | `python -m examples.law_scoreboard --fallback --name-year` |
| financial audit | built | `py -3.12 -m examples.audit_scoreboard` |
| supply-chain provenance | demo | inline demo (Part IV) |
| court overhead | measured ~130µs/claim | no-op-gate benchmark |
| full suite | 44 passed, 1 skipped | `python -m pytest -q` |

Every "proven" claim in this manual corresponds to a test or a quoted run.
Everything in Parts III–IV beyond the demos is marked reachable, not done — an
honest ledger of possibility, which is the only kind this system would allow.
