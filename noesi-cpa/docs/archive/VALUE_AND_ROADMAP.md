# noesi — value thesis and roadmap

> **Archived 2026-07-17.** This is the original 2026-07-13 critical assessment,
> retained for its market thesis and honest maturity table. Its "what noesi is
> today" snapshot predates the human-in-the-loop workflow layer. For the current
> product state and roadmap see `docs/AUDIT_SYSTEM_VALUE_AND_ROADMAP.md`; for the
> current build state see `SESSION_HANDOFF.md` and `docs/MANUAL.md`.

*Written 2026-07-13. A critical assessment, not a pitch. Companion to
`../../ARCHITECTURE_MAP.md`, which maps what is load-bearing vs relic in the code.*

---

## 0. The one-paragraph thesis

Most audit and forensic-analytics tools output a **score** — an anomaly rank, a
risk rating — and leave the human to trust it. noesi's differentiated idea is
not a better score. It is a **verdict-and-receipt discipline**: keep both sides
of every reconciliation, check whether they *agree at the overlap*, and treat
the obstruction to gluing them as the finding — while refusing (out loud) to
conclude anything it cannot ground. Every verdict is one of a small honest
vocabulary (agree / tension / clash / can't-compare), carries the exact rows
that produced it, and is sealed with a content hash. That combination —
**seam-coherence detection + first-class refusal + tamper-evident receipts +
strict separation of exceptions from advisory risk** — is genuinely
under-served in the market. The rest of this doc is honest about where that is
real and where it is not yet.

---

## 1. What noesi actually is today

**This is an audit tool.** The spine is: *ingest a real company's books → run
seam/exception checks → emit refusal-bearing, receipted verdicts.* As of
2026-07-13 that spine runs end-to-end on **real company books** (the ACL sample
corpus), not just synthetic fixtures. Capabilities, at honest maturities:

| Capability | What it does | Data maturity | On-intent? |
|---|---|---|---|
| **`audit` — ACL ingestion** (`acl.py`, `policy.py`, `rockwood.py`) | read real ACL layouts + fixed-width FIL (refusing native-binary variants); policy-seam and referential-integrity checks on real company data | **Real company books** (DigiLink/Cypress/Metaphor/Rockwood tutorial corpus): Cypress 8 CLASH, Metaphor 3 ORPHAN, Rockwood 15 referential ORPHANs, all receipted | **The spine — highest** |
| **`audit` — reconstructed benchmark** (`run.py`) | ~20 recompute/exception procedures across all cycles, graded, receipted | Reconstructed synthetic (17/17); *mechanism* proof, not field accuracy | Core, but synthetic |
| **`ap`** (AP recovery) | duplicate / split / overbill / unsupported-payment detection with invoice-identity collapse | Ran on real Schmidt disbursements (735 payments); synthetic scoreboard | High |
| **`seam`** (verdict core) | the canonical verdict envelope + SHA-256 receipts + refusal vocabulary; bridges to sibling KOMPOSOS math (sheaf / Gray / homology) | Contract-proven, not field-proven | Core infrastructure |
| **`fs`** (EDGAR forensics) | Beneish M / Altman Z'' on real SEC XBRL filings; receipted, refuses on missing inputs | Real public data; verified live on AAPL FY2022 | **Side capability** — public-company screening, *not* the single-company audit intent |
| **`aero`** (DRIFT monitor) | degradation detection on turbofan telemetry | Synthetic strong; no real NASA file run | Adjacent domain |
| **`noesis` core** (organism) | the live observe→propose→judge→remember loop; hot-swappable organs; the honesty gate | Research artifact; falsifiable scoreboard | Indirect (see §6.3, §7) |

> **Correction (2026-07-13).** An earlier draft of this doc led with `fs`/EDGAR
> as the headline near-term win. That was a wrong turn: the project intent, and
> the corpus in the repo, are **single-company audit on real books**. `fs` is a
> genuine side capability but not the spine. §5 and §7 below are rewritten to
> reflect the real intent.

The load-bearing invariant shared by all of these is documented in
`ARCHITECTURE_MAP.md §1`. This doc is about whether anyone would *pay* for it.

---

## 2. The market, honestly

The forensic/audit-analytics market is not empty. Be specific about who owns
what, so we don't claim a gap that isn't there.

- **Scripting analytics — ACL (now Diligent HighBond), IDEA (CaseWare).**
  The incumbents. *The ACL sample corpus in this repo is literally from this
  world.* They run user-written scripts over extracted tables. They have no
  seam thesis, no refusal discipline, no content receipts, and no notion of
  "I cannot check this." They are powerful and old.
- **AI GL anomaly — MindBridge.** The closest competitor in spirit: ensemble
  risk scoring over the general ledger. But it outputs a **risk score per
  entry**, which is exactly the black-box-ish artifact our thesis argues
  against. It does not frame findings as gluing obstructions, does not refuse,
  and does not separate a *recompute exception* from an *advisory flag*.
- **Evidence automation — DataSnipper, Fieldguide, Trullion.** Fast-growing.
  They automate *document-to-workpaper linking* and narrative drafting. This is
  a different axis (evidence handling), **not detection math**. Notably, this is
  the axis where an LLM genuinely shines and where noesi currently does nothing —
  see the AI-CPA harness in §6.
- **Workflow / GRC — AuditBoard, TeamMate (Wolters Kluwer), Workiva.** Own the
  engagement/workflow layer. Not detection engines.
- **Big-4 internal — Deloitte Omnia, PwC Aura/Halo, EY Canvas/Helix, KPMG
  Clara.** Proprietary, not for sale, not available to mid-market/SMB firms or
  internal-audit teams at ordinary companies.

**Where the real gap is.** Not "another anomaly detector" — that lane is full.
The gap is a **defensible verdict layer**: an output that is not a score but a
*reproducible, refusal-bearing, human-auditable verdict with the exact evidence
and a tamper-evident seal.* As regulators (PCAOB in particular) scrutinize how
firms use automated data analytics and, increasingly, AI, the ability to hand a
reviewer a receipt that says *"here is the finding, here are the four rows, here
is the hash, and here is the list of things I explicitly refused to conclude"*
is a compliance asset nobody is selling cleanly.

---

## 3. The genuinely differentiated ideas (and their proof)

Four things here are real, and each has a falsifiable demonstration in the code
— not a slogan.

1. **Seam / gluing-obstruction detection.** A netted or pre-merged reconciliation
   is *mathematically incapable* of finding a symmetric disagreement — the mean
   looks normal. noesi keeps both sides and checks the overlap. **Proof:** the
   `MergedChecker` control has recall 0.00 on exactly the clashes the seam
   checker catches; the naive ERP control recovers $56k where the seam-aware AP
   pass recovers $758k of $758k at risk.

2. **Refusal as a first-class verdict.** `ORPHAN` (only one side saw it),
   `HOLLOW` (evidence doesn't carry the claim), `AMBIGUOUS`, and explicit
   coverage refusal. **Proof (on real books):** the ACL reader *refuses* native
   ACL-binary columns instead of decoding garbage, and refuses any FIL whose
   byte length isn't a whole number of records; Rockwood's coverage report names
   the two refused columns and the procedures it *can't* run (no GL trial balance,
   no answer key) rather than faking them; the AP engine refuses invoice/PO
   checks on the Schmidt file because those columns don't exist. Most tools emit a
   number regardless.

3. **Content-addressed receipts.** Every verdict carries a SHA-256 over its
   serialized content; altered content is rejected. **Proof:** `test_seam.py`
   tampers with a receipt and the envelope rejects it. *(Honest limit: these are
   reproducible and tamper-evident, not signed, append-only, or independently
   witnessed. See §8.)*

4. **Exceptions strictly separated from advisory risk.** A recompute exception
   bears precision; an advisory flag selects work for a human and is never
   counted as a false positive just because the reviewed item was clean. **Proof:**
   the audit report keeps `exception_totals` and `advisory_coverage` in separate
   buckets and a mutation test proves truth labels never drive detection. This is
   the exact opposite of a single blended risk score.

**The honest core value in one line:** noesi is not "AI that finds fraud." It is
**"an engine that produces audit conclusions you can defend to a reviewer, a
regulator, and a court — with the evidence attached and the refusals stated."**

---

## 4. Where it is a toy today (be critical)

- **The audit recompute detectors are standard.** Recomputing depreciation or a
  straddling-period accrual is table stakes; any ADA does it. The differentiation
  is the verdict/receipt/refusal *wrapper*, not the arithmetic inside.
- **No real ground truth.** 17/17 and 18/18 are *reconstructed synthetic*
  benchmarks. There is no licensed casebook provenance and no blind-labeled real
  engagement. Precision/recall on synthetic data proves the *mechanism*, not
  field accuracy. Say this every time.
- **The "living organism" is engineering elegance, not a customer benefit — yet.**
  A CPA does not care that the judge hot-reloads in 250 ms. That property becomes
  valuable only if reframed as *continuous audit* (§7).
- **No UI, no workflow, no multi-user, no evidence-document handling.** DataSnipper's
  entire business (linking a number to its supporting PDF) is absent here.
- **Ingestion is the real wall — now partly climbed.** The ACL reader ingests one
  real, well-specified format (fixed-width FIL + ACL layouts) and Rockwood proves
  a whole company maps into an `Engagement`. But *arbitrary* messy client books
  (CSV/Excel/ERP exports with no layout) still have no general normalizing
  adapter, and the reconstructed-audit detectors can still `KeyError` on a schema
  they don't expect. One format down; the long tail remains. (That long tail is
  the best job for an LLM — §6.)
- **Real books, but no labels.** The ACL corpus is real company data, but it is a
  publisher *tutorial* corpus with no fraud/error answer key. Rockwood's 15
  referential orphans are genuine control findings, but noesi cannot report
  precision/recall on them — and correctly refuses to. Field accuracy still needs
  a labeled or blind-injection engagement.
- **Not a CPA opinion.** Materiality, sampling sufficiency, and attestation are
  professional judgments the engine cannot make.

---

## 5. Quick wins — real value, achievable fast, not being done easily elsewhere

Ranked by (value × how-close-it-already-is). Centered on the actual intent:
**single-company audit on real books.**

### 5.1 Single-company audit on real ACL books — **spine now runs (2026-07-13)**
This is the intent, and it works end-to-end on real company data:
- `acl.py` reads real ACL layouts + fixed-width FIL and **refuses** native-binary
  variants (verified: reproduces DigiLink's saved 59-row result, every decodable
  cell matching ACL's own export).
- `policy.py` runs archive-supplied **policy seams**: Cypress prohibited-merchant
  (8 CLASH, on 33,558 real transactions) and Metaphor invalid-product-code
  (3 ORPHAN).
- `rockwood.py` maps a **whole company** (17 tables) into an `Engagement` and runs
  **referential integrity** across the subledgers — 15 receipted ORPHANs (payments
  with no voucher, shipments to unknown customers) — with an explicit coverage/
  refusal report and **no faked precision/recall** (there are no labels).

*The remaining step to a defensible field number:* one real engagement with a
maintained answer key (or a documented blind-injection experiment), so recall/
precision means something. And extend ingestion past ACL-format FIL to the messy
CSV/Excel/ERP exports real clients actually hand you (§7, Phase 1). Nobody sells
"ingest a company's books and get receipted, refusal-bearing exceptions with the
coverage stated" for mid-market/internal-audit teams — this is the wedge.

### 5.2 AP recovery on a real company (Rockwood → gov spend)
Wire the existing AP engine onto Rockwood's Payments/Vouchers for a real
duplicate/split/overbill pass on a whole company, then point it at USAspending /
state-comptroller open payment data for a **real, non-synthetic** recovery
scoreboard. Recovery audit is a paid industry (contingency-fee firms take a cut
of what they claw back). A receipted, refusal-bearing recovery report is both a
marketing artifact and a genuine result.

### 5.3 The receipt layer as a standalone "trust wrapper"
The verdict envelope + refusal vocabulary + content hash is useful *independent
of noesi's own detectors.* Packaged alone, it lets a firm wrap **their existing
ADAs** in a PCAOB-defensible, tamper-evident, refusal-bearing receipt. This is a
smaller, sharper product than "replace your audit tool," and it sidesteps the
ingestion wall because the firm brings their own findings.

### 5.4 Public-company red-flag screener (`fs`) — a *side* capability, already built
`python -m noesis.fs --ticker AAPL --fy 2022` pulls as-reported SEC EDGAR figures,
computes Beneish M / Altman Z'', and emits receipts (advisory TENSION on a flag,
ORPHAN refusal on missing inputs). It's genuine and demoable on free public data —
but it is *public-company screening*, a different product from the single-company
audit intent. Keep it as a bonus demo; do not let it become the roadmap (it did
once — see the §1 correction).

### 5.5 Continuous / event-driven audit (the organism, reframed)
See §6.3. This is the one place the "living loop" becomes a customer benefit
rather than a research curiosity.

---

## 6. The two-brain architecture: a living auditor + an AI-CPA harness

You asked whether to run KOMPOSOS math and an LLM in tandem — "a living auditor,
but also with all the tools, and maybe even a second agent/harness for an AI to
be a real CPA, with the organism, which also has an LLM pillar." This is the
right instinct, and the repo is already shaped for it. The discipline that makes
it *trustworthy* is already in `judge.py`: **the LLM gets zero special
treatment; ungrounded proposals die.**

Three pillars, with a strict rule about who is allowed to *conclude*:

```
  PILLAR 1 — DETERMINISTIC DETECTORS        PILLAR 3 — LLM ORGANS
  (recompute, seam, Beneish, Benford)       (propose, never conclude)
  cheap · checkable · never hallucinate     ·  conjecturer: propose checks/
        \                                      hypotheses a fixed rule can't
         \                                   ·  CPA-harness agent: the
          \                                     judgment-heavy work (§6.2)
           \                                    /
            v                                  v
        PILLAR 2 — THE HONESTY GATE (judge + seam verdict)
        AGREE / TENSION / CLASH / ORPHAN / HOLLOW / REJECT
        · every finding grounded in real evidence or it dies
        · every surviving verdict sealed with a content receipt
        · the LLM's honest score = its survival rate (memory.report)
```

### 6.1 Why this is the correct shape for AI-in-audit
The failure mode of "LLM finds the fraud" is that you cannot defend it — it
hallucinates, and its rationale is decoration. noesi already inverts this: the
LLM is *one proposal source among several*, and the watcher is a deterministic,
checkable gate. The measured dynamic (README) is honest: the deterministic
composer outraces the LLM on anything mechanical, so the LLM only earns its keep
on conjectures a fixed rule cannot make. **That is exactly the division of labor
a real audit wants:** rules do the recomputation; the LLM does the judgment and
the reading — and *nothing the LLM says becomes a conclusion until it survives
the gate and gets a receipt.*

### 6.2 What the "CPA harness" LLM should actually do
Not detection. The high-value, judgment-heavy, currently-unautomated work:

- **Ingestion / normalization** — map messy real client books to the schema.
  This is the §4 wall, and it is exactly what LLMs are good at. Every mapping it
  proposes is checked (does the tie foot? do controls reconcile?) before it is
  trusted.
- **Reading unstructured evidence** — leases, debt covenants, board minutes,
  contracts — and proposing the accounting consequence (which then gets recomputed
  deterministically).
- **Drafting workpaper narratives** from receipted findings — the DataSnipper/
  Fieldguide axis noesi is missing.
- **Proposing materiality and scope** — as *proposals* a human accepts, never as
  silent decisions.

### 6.3 "Living auditor" = continuous audit
Run the organism event-driven over a client's ledger: re-check on every new
transaction batch, hot-swap detectors as the client's rules change, emit a
receipt stream. Everyone else's model is year-end batch. A continuously-running,
receipted monitor is a real product difference — and it is the one framing in
which the hot-swap machinery stops being a party trick and becomes the feature.

---

## 7. Roadmap

Phased. Each phase should end with a *falsifiable, non-synthetic* result, not a
feature list.

### Phase 0 — The single-company spine on real books — **largely done (2026-07-13)**
- ~~Read real ACL layouts + FIL, refusing native variants~~ **done** (`acl.py`).
- ~~Policy-seam checks on real transactions~~ **done** (Cypress/Metaphor,
  `policy.py`).
- ~~Map a whole company into an `Engagement` with explicit coverage/refusal~~
  **done** (Rockwood, `rockwood.py`; 15 receipted referential orphans, no faked
  precision/recall).
- **Remaining:** wire the supplied ACL procedure parameters into receipts
  (handoff step 5); wire `noesis.ap` onto Rockwood payments for a recovery pass.
- **Adopt `ARCHITECTURE_MAP.md` as the repo's contract** so the next agent
  (and you) stop getting lost.

### Phase 1 — From one format to real, messy books + a real label (1–2 months)
- **Generalize ingestion past ACL-format FIL**: a normalizing adapter with a
  coverage/refusal gate for CSV/Excel/ERP exports (no more `KeyError`). This is
  the existential wall (§4) and unlocks every subsequent real-client claim.
- **One labeled engagement**: a maintained answer key or a documented
  blind-injection experiment, so a real precision/recall means something (the ACL
  corpus is unlabeled by design).
- AP recovery on public government payments (§5.2): real duplicate/split
  scoreboard, receipted.
- Exit: a real company's books ingested, audited, and receipted — with either a
  graded accuracy number or an explicit "unlabeled, coverage stated" statement.

### Phase 2 — The trust wrapper as a product (2–4 months)
- Package the verdict/refusal/receipt layer to wrap *externally-supplied*
  findings (§5.3). Sidesteps ingestion.
- Harden receipts toward the §8 limits: append-only log, optional signing.
- Exit: a firm can run their own ADA through noesi and get a PCAOB-defensible
  receipt bundle.

### Phase 3 — The AI-CPA harness (4–8 months, the optimal-value bet)
- Build the Pillar-3 CPA-harness agent (§6.2): ingestion, unstructured-evidence
  reading, workpaper drafting — all gated and receipted.
- Continuous/event-driven mode over a real ledger (§6.3).
- Exit: a *living auditor* that ingests messy books, proposes and recomputes,
  refuses honestly, drafts the workpaper, and hands a human a receipt trail — with
  the LLM's survival rate reported as its honest score.

### Phase 4 — UI (do it last, deliberately)
A UI is not the value; the verdict discipline is. But the *optimal* UI is
specific and worth naming: **not a dashboard of scores — a reviewable verdict
ledger.** Each row is a verdict; expanding it shows the exact evidence rows, the
receipt hash, and — the differentiating panel — **an explicit "Refused / Not
Concluded" section.** Adjustable thresholds (materiality, tolerance, Benford
bands, PO-required floor) are first-class controls that *regenerate receipts*, so
the reviewer can see how a judgment changes the finding. That "show me what you
refused to conclude, and let me move the threshold and watch it re-decide" view
is the out-of-the-box thing no competitor offers, because their black-box scores
have nothing to expose.

---

## 8. Honest risks — what would kill this

- **The ingestion wall (§4) is existential.** If mapping real books stays
  manual, every real-data claim stalls. Phase 1's adapter is not optional.
- **"Reconstructed benchmark" is not "validated."** If a synthetic 17/17 is ever
  presented as field accuracy, the credibility that the whole honesty thesis
  depends on is gone. The discipline is the product; do not undercut it.
- **Receipts are not yet what the word implies.** Reproducible and tamper-evident,
  but not signed, append-only, or independently witnessed. Close this before
  selling "audit trail."
- **The math is stranded (see `ARCHITECTURE_MAP.md`).** The categorical/sheaf
  power that is the intellectual differentiator lives mostly in the domain
  bridges and is only *borrowed as vocabulary* by the audit/AP surface. If it
  stays unfused, competitors with plainer engines but real products win on
  execution. Fusing the actual gluing-obstruction computation into accounting
  reconciliations (not just labeling a z-test `CLASH`) is the deep moat.
- **Regulatory framing cuts both ways.** "AI in audit" invites scrutiny. noesi's
  refusal-and-receipt discipline is an *asset* here — but only if never oversold.

---

## 9. Bottom line

The score-detector lane is crowded and noesi should not fight there. The
defensible, un-owned position is **the honest verdict layer**: seam-coherence
findings, first-class refusal, tamper-evident receipts, and a strict wall
between exceptions and advisory risk — with an LLM harness that *proposes and
reads but never concludes.* The proof that this is real, not a slide, is that the
spine already ingests a **whole real company's books** (Rockwood, via the ACL
reader) and emits receipted, refusal-bearing findings — the single-company audit
intent, working. The biggest wall is generalizing ingestion past one format to
messy real client books; the deepest moat is fusing the KOMPOSOS math into the
accounting seam instead of borrowing its vocabulary. Build in that order —
ingestion first, then a labeled engagement, then the reviewable verdict-ledger
UI and the AI-CPA harness. `fs`/EDGAR is a bonus, not the plan.
