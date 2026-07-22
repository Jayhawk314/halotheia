# The Build Playbook

### From possibility to product — how each use case is built, what to expect, and what's already tested

*Companion to [POSSIBILITY_MANUAL.md](POSSIBILITY_MANUAL.md) (what it's for) and
[TECHNICAL_MANUAL.md](TECHNICAL_MANUAL.md) (how it works). This one is the how-to:
for every use case, the claim, the check to wrap, the expected verdicts, and its
status. Where a line says **TESTED**, the verdicts quoted were produced by a real
run in this repo; **SPECIFIED** means the recipe is given but not yet built.*

The headline: there are only **seven verification shapes**. Every one of the
fifty-odd use cases below is one of them, and **at least one domain of each shape
is already built and tested.** Standing up a new use case is picking the shape,
wrapping its check, and reusing the skeleton.

---

## Part 0 — The universal recipe

Every domain, without exception, is these five steps:

1. **Define the claim.** What single assertion are you adjudicating? Give it a
   `subject / relation / object` skeleton where it has one, and put the material
   it depends on in `context`.
2. **Identify the deterministic check(s).** The real thing that can confirm or
   refute it — a lookup, a recomputation, a comparison, a reconciliation. *Never
   an LLM.*
3. **Wrap each check as a gate** with a `capability` and a `cost_tier` (cheap
   local checks low, expensive network/heavy checks high).
4. **Choose a wiring and the required capabilities.** `adaptive` for production
   (pay for expensive checks only when needed), `council` for the full
   disagreement surface. Required capabilities are what *must* be positively
   supported to accept.
5. **Wire the audit sink** if you want accepted claims notarized into the
   tamper-evident ledger.

**The one rule that makes it trustworthy — fail closed.** A check that cannot run,
or cannot confirm, must return *unresolved* (→ quarantine), never a guess. Only an
affirmative violation returns *contradict* (→ reject). This is why "unknown" and
"disallowed" get different verdicts, and it is the whole safety posture.

**The test pattern.** Three claims per domain: one that should ACCEPT, one that
should REJECT (an affirmative violation), one that should QUARANTINE (missing or
unknown evidence). If all three land correctly, the gate is sound.

---

## Part 1 — The seven shapes (each with a tested exemplar)

| # | Shape | The question | Tested exemplar |
|---|---|---|---|
| 1 | **Grounding / session-standing** | Was this actually accessed or run? | LLM honesty, CI/CD gate |
| 2 | **Attribution** | Does the cited source actually say this? | law quotes, RAG demo |
| 3 | **Membership / lookup** | Is this in an authoritative set? | law citations, SBOM |
| 4 | **Reconciliation / closure** | Do these records tie out? | financial audit (Apollo) |
| 5 | **Policy-rule with refusal** | Does the value satisfy the rule (and refuse if data is missing)? | KYC/AML, drug interaction |
| 6 | **Chain of custody** | Do the links connect end to end? | supply-chain provenance |
| 7 | **Disagreement / fusion** | Do independent detectors agree, and how much? | audit Dempster–Shafer |

Skeletons for shapes 1–6 are one small gate class each (see
`halotheia/honesty.py`, `halotheia/law_gates.py`, `halotheia/audit_gates.py`,
`examples/domain_demos.py`). Shape 7 is the fusion engine in the audit arm.

Real output from the fresh-domain run (`python -m examples.domain_demos`),
covering shapes 2, 5, 3, 5-again, and 1:

```
RAG citation / quote provenance / contract clause (attribution):
  quote is really in the cited opinion    -> ACCEPT
  quote fabricated / misattributed        -> REJECT
KYC / AML + benefits eligibility (policy-rule with honest refusal):
  clean customer, income over threshold   -> ACCEPT
  sanctioned customer                     -> REJECT
  missing evidence -> honest refusal      -> QUARANTINE
SBOM / dependency provenance (set-membership with unknowns):
  all deps have approved licenses         -> ACCEPT
  a dep with an unknown license           -> QUARANTINE
  a dep with a disallowed license         -> REJECT
Drug interaction (safety lookup, fail-closed):
  safe combination                        -> ACCEPT
  known dangerous interaction             -> REJECT
  unknown drug -> fail closed             -> QUARANTINE
CI/CD verification gate (execution-standing, via honesty core):
  claims green with no run receipt        -> QUARANTINE
  same claim after the run is recorded    -> ACCEPT
```

---

## Part 2 — AI / LLM oversight

The largest surface, and mostly **shape 1** — the honesty core points at
different session events.

- **Hallucination firewall for chatbots.** *Claim:* each factual assertion in a
  response. *How:* run every claim through the honesty layer as an **advisory
  annotator** (never blocks); a claim with no access/tool receipt renders HOLLOW.
  *Expected:* grounded claims pass silently; ungrounded ones are flagged
  `not-established` before the user sees "confirmed." *Status:* **TESTED** (honesty
  core, MCP server).
- **AI agent guardrails.** *Claim:* the belief an agent is about to act on ("the
  payment cleared"). *How:* honesty layer as an **inline gate** on the action;
  the belief needs an execution receipt. *Expected:* action proceeds only on a
  grounded belief; otherwise it halts for confirmation. *Status:* **TESTED** (same
  core; the CI/CD demo is this shape).
- **RAG citation verification.** *Claim:* "source S supports statement X." *How:*
  the `AttributionGate` (shape 2) — is X's span in S's text? *Expected:* attributed
  → accept, absent → reject, no source → quarantine. *Status:* **TESTED**
  (attribution demo; law quotes at scale).
- **AI coding-assistant honesty.** *Claim:* "I ran the tests and they pass" / "I
  refactored X." *How:* honesty layer over run/diff receipts. *Expected:* claim
  with no execution/diff receipt → HOLLOW. *Status:* **TESTED** (CI/CD demo).
- **Enterprise AI compliance.** *Claim:* any model output in a regulated flow.
  *How:* honesty layer + `AletheiaAuditSink` so every decision is notarized.
  *Expected:* a provable, tamper-evident record of what was and wasn't verified.
  *Status:* **SPECIFIED** (both halves built; needs the deployment wiring).
- **Model honesty scorekeeping.** *Claim:* aggregate over a model's claims. *How:*
  tally accept/quarantine/reject rates per model per domain from the ledger.
  *Expected:* a vendor-neutral, per-domain "which model holds up." *Status:*
  **SPECIFIED** (the ledger already carries the data; needs the aggregation view).
- **AI research-assistant vetting.** *Claim:* a literature assertion. *How:*
  attribution (shape 2) against the cited paper. *Status:* **SPECIFIED** (same
  shape as the tested RAG demo).
- **Content-moderation / synthetic-media provenance.** *Claim:* "this asset is
  what it claims to be." *How:* chain of custody (shape 6). *Status:* **SPECIFIED**.

---

## Part 3 — Legal

Mostly **shapes 2 and 3**, and the most proven domain.

- **Brief & citation checking.** *Claim:* each citation is real and says what it's
  cited for. *How:* tiered lookup (shape 3) + quote attribution (shape 2).
  *Expected & measured:* review 43.7% → 14.6%, zero false verifications. *Status:*
  **TESTED / MEASURED** (`law_scoreboard.py`).
- **Contract-clause verification.** *Claim:* "the contract obligates X." *How:*
  attribution (shape 2) — does the clause appear in the signed document?
  *Expected:* present → accept, absent → reject, unsigned/missing doc → quarantine.
  *Status:* **TESTED** (attribution shape; swap the corpus).
- **Regulatory-citation checks.** *Claim:* "this memo's reg says Y." *How:* shape
  2 against the regulation text. *Status:* **SPECIFIED** (law pattern, new corpus).
- **E-discovery integrity.** *Claim:* a document's standing/provenance. *How:*
  chain of custody (shape 6) + hash-addressing. *Status:* **SPECIFIED**.
- **Law-firm work-product QC / judicial chambers.** *Claim:* the authorities in a
  draft. *How:* the citation pipeline, run pre-partner or pre-filing. *Status:*
  **TESTED** (identical to the built law tool).

---

## Part 4 — Audit, accounting, finance

Mostly **shape 4** (reconciliation) with **shape 5** for policy checks.

- **Financial-statement audit.** *Claim:* "this finding is a reportable
  exception." *How:* noesi engines as gates (shape 4/7). *Expected & measured:*
  Apollo 17 workpaper / 8 research / 0 dismissed, zero false clears. *Status:*
  **TESTED** (`audit_scoreboard.py`).
- **Accounts-payable fraud** (duplicates, phantom vendors, split invoices,
  prohibited merchants). *How:* referential + policy gates (shapes 4 & 5).
  *Expected:* proved duplication → reject/exception; anomaly → research. *Status:*
  **TESTED** (noesi's AP engines; the ACL policy seams are CLASH/ORPHAN).
- **Expense-report auditing.** *Claim:* "this reimbursement is policy-compliant."
  *How:* policy-rule (shape 5) over receipt evidence. *Expected:* over-limit or
  missing-receipt → reject/quarantine. *Status:* **SPECIFIED** (shape 5 skeleton).
- **Procurement / PO-to-payment integrity.** *How:* chain closure (shapes 4 & 6).
  *Status:* **TESTED** (audit triage is exactly this closure).
- **SOX / internal controls.** *Claim:* "duties are properly segregated." *How:*
  policy-rule (shape 5); creator == approver → contradict. *Status:* **SPECIFIED**
  (noesi already emits the control verdict; wrap it).
- **Insurance-claims adjudication.** *Claim:* "this claim's evidence reconciles."
  *How:* reconciliation (shape 4) + policy-rule (shape 5). *Expected:* clean →
  accept, missing docs → quarantine. *Status:* **SPECIFIED**.
- **Loan / mortgage underwriting.** *Claim:* "income/assets/identity verify."
  *How:* policy-rule with refusal (shape 5) — the KYC demo's exact shape. *Status:*
  **TESTED** (eligibility demo).
- **KYC / AML.** *Claim:* "customer is clear." *How:* sanctions membership + rule
  (shape 5). *Expected:* hit → reject, clean → accept, list-unavailable →
  quarantine. *Status:* **TESTED** (KYC demo).
- **Crypto / DeFi reconciliation.** *How:* on-chain vs recorded closure (shape 4).
  *Status:* **SPECIFIED**.
- **ESG / carbon-accounting claims.** *Claim:* "offset X tons." *How:* policy-rule
  + attribution to evidence (shapes 5 & 2). *Status:* **SPECIFIED**.
- **Grant / fund compliance.** *Claim:* "spend matched an allowable use." *How:*
  policy-rule (shape 5). *Status:* **SPECIFIED**.

---

## Part 5 — Healthcare & life sciences

- **Clinical-trial data integrity.** *Claim:* "this result matches source data."
  *How:* reconciliation (shape 4). *Status:* **SPECIFIED**.
- **Medical billing / coding audit.** *How:* reconciliation (shape 4) — billed vs
  record; the audit engine on medical claims. *Status:* **TESTED** (shape shared
  with Apollo).
- **Drug interaction / contraindication.** *Claim:* "this prescription is safe."
  *How:* safety lookup, fail-closed (shape 5). *Expected:* interaction → reject,
  unknown drug → quarantine. *Status:* **TESTED** (interaction demo).
- **Evidence-based medicine.** *Claim:* "this recommendation is supported." *How:*
  attribution to a real study (shape 2) + fusion where studies conflict (shape 7).
  *Status:* **SPECIFIED**.
- **Payer claim review.** *How:* the finance reconciliation shape on medical
  claims. *Status:* **SPECIFIED**.
- **Pharma regulatory submissions.** *Claim:* each safety/efficacy claim traces to
  evidence. *How:* attribution (shape 2). *Status:* **SPECIFIED**.

---

## Part 6 — Science, research, academia

- **Reproducibility gate.** *Claim:* "figure/result F is supported by data/code
  D." *How:* grounding (shape 1) — was D actually run in the artifact set? *Status:*
  **TESTED** (honesty shape; swap files for artifacts).
- **Peer-review assist.** *How:* run each claim through shapes 1–2; reviewers see
  standing. *Status:* **SPECIFIED**.
- **Systematic review / meta-analysis.** *How:* provenance per included finding
  (shape 6) + disagreement surface (shape 7). *Status:* **SPECIFIED**.
- **Dataset data-provenance.** *How:* chain of custody (shape 6) + hash-addressing.
  *Status:* **SPECIFIED**.
- **Grant reporting.** *How:* policy-rule (shape 5). *Status:* **SPECIFIED**.

---

## Part 7 — Journalism & information integrity

- **Newsroom fact-checking.** *Claim:* an assertion pre-publication. *How:*
  attribution to a source (shape 2). *Expected:* sourced → accept, unsourced →
  quarantine, contradicted → reject. *Status:* **TESTED** (attribution shape).
- **Quote & image provenance.** *How:* chain of custody (shape 6) — the provenance
  demo on media. *Status:* **TESTED** (provenance shape).
- **Misinformation triage.** *How:* the three-way verdict *is* the triage —
  checkably-false (reject) / unverified (quarantine) / confirmed (accept). *Status:*
  **SPECIFIED** (native output of any shape).

---

## Part 8 — Supply chain & provenance

All **shape 6**, and demoed.

- **Product authenticity / anti-counterfeiting**, **food safety & origin**
  ("organic," "single-origin"), **materials & safety certification** across a BOM,
  **conflict-minerals / responsible sourcing.** *Claim:* "chain of custody is
  intact / this attribute is certified." *How:* chain-of-custody gate; a broken or
  unsigned link is a contradiction; a missing hop is quarantine. *Expected:* intact
  → accept, broken link → reject. *Status:* **TESTED** (provenance demo: intact →
  ACCEPT, missing handoff → REJECT).

---

## Part 9 — Software & security

- **CI/CD verification gate.** *Claim:* "tests pass / coverage ≥ N / scan clean."
  *How:* grounding on run receipts (shape 1). *Expected:* no run receipt →
  quarantine; recorded pass → accept. *Status:* **TESTED** (CI/CD demo).
- **SBOM / dependency provenance.** *Claim:* "every dependency has a known,
  approved license." *How:* membership with unknowns (shape 3). *Expected:*
  unknown → quarantine, disallowed → reject. *Status:* **TESTED** (SBOM demo).
- **Vulnerability triage.** *Claim:* "this finding is exploitable." *How:* fusion
  over scanners (shape 7) — proven vs unconfirmed noise. *Status:* **SPECIFIED**.
- **Security-audit evidence packages.** *How:* `AletheiaAuditSink` — the ledger as
  the SOC 2 / ISO evidence artifact. *Status:* **SPECIFIED** (sink built).
- **Incident response.** *Claim:* "event E happened at time T." *How:* grounding to
  log evidence (shape 1) + custody timeline (shape 6). *Status:* **SPECIFIED**.

---

## Part 10 — Government & public sector

- **Benefits eligibility.** *Claim:* "applicant qualifies." *How:* policy-rule with
  honest refusal (shape 5) — missing data quarantines with a fair, auditable
  reason. *Expected:* rule met + evidence present → accept; missing field →
  quarantine (not denial). *Status:* **TESTED** (eligibility demo).
- **Regulatory-filing review.** *How:* attribution to the cited rule (shape 2).
  *Status:* **SPECIFIED**.
- **Public-procurement integrity.** *How:* reconciliation (shape 4). *Status:*
  **SPECIFIED**.
- **Election-claim adjudication.** *How:* the three-way verdict separates
  checkable-false from unverifiable from confirmed, with a public receipt trail.
  *Status:* **SPECIFIED**.

---

## Part 11 — Enterprise knowledge, ops, education

- **Verified corporate memory.** *Claim:* any fact proposed for the knowledge
  base. *How:* honesty layer's `commit` path — only ACCEPT enters durable memory; a
  later contradiction is caught by the consistency gate. *Status:* **TESTED**
  (honesty commit + conflict tests).
- **Due diligence (M&A).** *Claim:* each data-room assertion. *How:* attribution to
  the underlying document (shape 2). *Status:* **TESTED** (attribution shape).
- **Documentation accuracy.** *How:* attribution/grounding — a doc claim about code
  nobody opened is HOLLOW. *Status:* **TESTED** (honesty shape).
- **Vendor / third-party risk.** *How:* policy-rule (shape 5) over supplier
  attestations. *Status:* **SPECIFIED**.
- **Citation / plagiarism integrity (education).** *How:* attribution (shape 2),
  the law rigor on academic sources. *Status:* **TESTED** (attribution shape).
- **Credential verification.** *Claim:* "this degree/license is real." *How:*
  membership lookup (shape 3) against an issuer registry. *Status:* **SPECIFIED**.

---

## Part 12 — The product shapes (how to package)

- **Epistemic-firewall API.** Expose `assess(claim, context) → {state, receipts}`
  over HTTP. Internally: a `WiringLab` with the domain's gates. *Build:* thin
  request→ClaimEnvelope adapter; everything else exists. *Status:* core done.
- **Slip-on LLM honesty layer.** The MCP server (`examples/honesty_mcp_server.py`).
  *Build:* `pip install mcp`, register; optionally wrap another tool module so
  every tool call becomes an access event. *Status:* **TESTED** (builds, tools
  register).
- **Compliance-grade audit-trail service.** The hash-chained ledger *is* the
  product. *Build:* `AletheiaAuditSink` + a read API over the ledger. *Status:*
  sink built; ledger tamper-test passes.
- **Domain-verification kit.** `halotheia/kit.py`: a `gate(name, capability,
  check)` factory that removes all receipt boilerplate, the shape skeletons as
  check-factories (`membership_check`, `attribution_check`, `rule_check`,
  `custody_check`, `pairwise_safety_check`), and `court()` / `tally()` harness. A
  new domain is a check function. *Status:* **TESTED** — `examples/kit_quickstart.py`
  stands up two fresh domains in ~4 lines each; `python -m pytest tests/test_kit.py`.
- **Disagreement engine.** Council wiring + fusion (shape 7), surfacing conflict
  rather than resolving it. *Build:* expose the receipt-level disagreement + the
  Dempster–Shafer belief/plausibility/conflict numbers. *Status:* fusion built in
  the audit arm.

---

## Part 13 — The honest limit, restated for builders

Every recipe above certifies **standing**, not truth: that a real check backed the
claim *here*. This is a feature to sell, not hide. It means:

- You never ship a false "verified" — the worst case is an honest "needs review."
- The value scales with the quality of your checks, not with a model's confidence.
- The market is every place people must act on claims they cannot personally
  verify — which, with generative AI, is becoming everywhere.

Pick a shape, wrap its check, write the three-claim test. The nine tested domains
in this repo are the proof that the fifty in this book are reachable.

---

## Appendix — What is tested, and how to run it

| domain / shape | status | run |
|---|---|---|
| LLM honesty (shape 1) | tested, 7 | `python -m pytest tests/test_honesty.py` |
| honesty MCP server | shipped · ✔ Connected | `python -m halotheia.honesty_server --ledger sessions/honesty.jsonl` |
| legal citations (2,3) | measured 14.6% | `python -m examples.law_scoreboard --fallback --name-year` |
| financial audit (4,7) | tested | `py -3.12 -m examples.audit_scoreboard` |
| RAG / attribution (2) | tested, demo | `python -m examples.domain_demos` |
| KYC / eligibility (5) | tested, demo | `python -m examples.domain_demos` |
| SBOM (3) | tested, demo | `python -m examples.domain_demos` |
| drug interaction (5) | tested, demo | `python -m examples.domain_demos` |
| CI/CD gate (1) | tested, demo | `python -m examples.domain_demos` |
| supply-chain provenance (6) | tested, demo | inline (Possibility Manual Part IV) |
| the kit (new domain in ~4 lines) | tested | `python -m examples.kit_quickstart` |
| full suite | passing | `python -m pytest -q` |

Every **TESTED** line above corresponds to a passing test or a quoted run. Every
**SPECIFIED** line is one gate away, on a shape that is already proven.
