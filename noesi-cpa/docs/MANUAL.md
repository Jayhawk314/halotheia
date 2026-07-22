# noesi — the manual

*How to run the tool, how it maps to a real audit, and the math underneath — written
so an auditor who last saw the math years ago and an engineer who never saw an audit
can both use it. Every concept is given twice:*

> **In plain English** — what it means and why you'd care.
>
> **Under the hood** — the mechanism, the module, and the math, for when you want it.

*Grounded in two reproducible development engagements: Rockwood (a public ACL tutorial
AP corpus) and Apollo Shoes (a reconstructed multi-cycle teaching case). They exercise
different parts of the workflow; neither is a substitute for a complete real-client
engagement.*

---

## Who should read what

- **Auditor / accountant** — read Parts 1–2 and the Glossary. You can skip every
  "Under the hood" block and work the stage UI, while supplying the judgments and
  external evidence the engagement requires.
- **Engineer / mathematician** — read Part 3 and the "Under the hood" blocks; Part 2
  tells you what each mechanism is *for*.
- **Reviewer / buyer / student** — read Part 1, then Part 5 (Honesty & limits). That is
  where the product's real claims and non-claims live.

---

## Table of contents

1. [What noesi is](#part-1--what-noesi-is)
2. [The audit, stage by stage](#part-2--the-audit-stage-by-stage)
3. [The engine room: core concepts and math](#part-3--the-engine-room)
4. [Reference: verdicts, commands, files](#part-4--reference)
5. [Honesty & limits — what it does *not* do](#part-5--honesty--limits)
6. [Glossary](#glossary)

---

## Part 1 — What noesi is

> **In plain English.** noesi is a local audit-workflow and evidence-analysis tool. Its
> AP/closure procedures can run over a **whole supplied population** rather than a sample,
> and it hands back findings with tamper-evident receipts. The operable engagement view
> then gives the auditor persistent risk, control, substantive, scope, and completion
> decisions. The stage UI can open Rockwood, Apollo, or a client role-file engagement
> assembled from vendor, employee, PO, voucher, payment, value-flow, bank and GL CSVs.
> Standalone GL analysis and the detector studio remain separate specialist entry points.

> **Under the hood.** noesi ingests books into an evidence graph, runs detectors that
> emit a canonical `SeamVerdict` (a content-addressed, SHA-256-sealed record in
> `noesis/seam/verdict.py`), classifies each verdict by *cycle × assertion × phase ×
> class* (`noesis/audit/unified.py`). The operable stage workflow persists separately in
> `state/engagement_workflow.json`; finding dispositions live in
> `state/dispositions.json`, and both are appended to `state/trail.jsonl`. The studio and
> MCP server expose detector/finding workflows, but they do not yet expose every stage
> decision available in the engagement view. Structural detectors are backed by the
> vendored categorical-math core (`KOMPOSOS-V-base/`).
> Versioned procedure contracts and the evidence-coverage compiler live in
> `noesis/audit/procedures.py`.

### The one promise: the product *is* the honesty

Three rules are load-bearing and never bent:

1. **Exceptions vs advisory are a hard wall.** A "proved exception" (a real dollar
   difference) is never mixed with an "advisory signal" (a risk flag). They are different
   kinds of thing and are labelled differently.
2. **Refusal is a first-class result.** "We cannot check payment-to-GL because the client
   gave us no general ledger" is recorded and sealed, not hidden.
3. **Receipts are tamper-evident, not authoritative.** A content hash proves the evidence
   wasn't altered after the fact. It does **not** prove the source was genuine, complete,
   or that a specific person signed it. The tool says so, every time.

### Running it (current entry points)

From this repository, use `.\.venv\Scripts\python.exe` (or activate the venv and use
`python` as shown below).

| You want to… | Run | What you get |
|---|---|---|
| Work Rockwood as a process | `python -m noesis.audit.engagement_view --serve` | Operable Planning/Risk/Controls/Substantive/Completion/Scope UI on `127.0.0.1` |
| Work the Apollo teaching case | `python -m noesis.audit.engagement_view --apollo --serve` | The same UI with ten routed risk signals and multi-cycle substantive findings |
| Turn the levers and re-run detectors | `python -m noesis.audit.studio` | A control panel; move materiality/tolerances and the engine re-decides and re-seals |
| Just see the ranked research queue | `python -m noesis.audit.ranking --materiality 5000` | The believed-dollars-at-risk ranking on the terminal |
| Work client AP/Bank/GL CSVs in the stage UI | `python -m noesis.audit.engagement_view --company X --fye 2025-12-31 --vendors v.csv --purchase-orders po.csv --vouchers inv.csv --payments pay.csv --bank bank.csv --gl gl.csv --serve` | One operable client engagement with lineage, closure findings, refusals and workflow gates |
| Produce an ingestion-only JSON report | `python -m noesis.audit.engagement_ingest ... --out report.json` | Mapped roles, lineage, control totals and engine coverage without launching the UI |
| Export the current Rockwood workpaper | `python -m noesis.audit.evidence_packet --workpaper wp.html` | Sealed receipts, persisted materiality and the same workflow-readiness blockers shown in the UI |
| Let an AI agent work findings | `python -m noesis.mcp.server` (needs `pip install -e .[mcp]`) | 9 MCP tools for detector runs, finding review/disposition, SAD, GL and screening; not all stage-workflow decisions yet |

> **In plain English.** The audit servers and persisted state are local: the UI binds to
> `127.0.0.1` and MCP uses a local pipe. Live SEC screening deliberately contacts EDGAR,
> and any external AI host has its own data-handling boundary; do not treat “local pipe”
> as proof that a connected agent is local.

---

## Part 2 — The audit, stage by stage

The engagement view (`--serve`) has Planning followed by **four core stages** — Risk,
Controls, Substantive, and Completion — plus the Forensic and Scope tracks. All stage
controls render and persist. Whether a stage contains automated evidence depends on the
files in the engagement; an empty evidence panel is not the same thing as a broken UI.

### What functions today — and what evidence it needs

| Area | Operable now | Rockwood | Apollo | What a real engagement still needs |
|---|---|---|---|---|
| Planning | Materiality amount, basis and rationale persist; client source-file rows, control totals and SHA-256 lineage are visible | Human input | Human input | Financial statements/trial balance, benchmark and auditor judgment |
| Procedure coverage | Executable/partial/blocked/not-selected matrix; selection rationale and grouped evidence requests | AP contracts compile from the ACL roles/fields | No contract compiler yet for the reconstructed cycle model | Approved intended procedures, mappings, required independent evidence and policy values |
| Risk | Assess routed signals; add/archive auditor-created risks; record level, response and stage conclusion | No automated signals, but manual risks can be added | 10 routed signals plus any manual risks | Current/prior financials, complete GL/JEs and business understanding |
| Controls | Assess routed observations; add/archive auditor-created controls; record design, implementation, operating effectiveness, reliance and stage conclusion | 1 population observation: 5,241/5,241 observed payments self-approved | No routed observations, but manual controls can be added | Approval logs, control descriptions, walkthroughs and test evidence |
| Substantive | Review and disposition routed exceptions/structural items; SAD updates live | 38 routed items: 15 monetary candidates, 22 structural items, 1 cleared batch receipt | 18 routed exceptions, 17 monetary candidates | Relevant subledgers and source documents; Bank + GL CSVs are needed for clearing/posting closure |
| Completion | Fail-closed blockers, six supported procedure records, SAD and readiness result | Initially blocked | Initially blocked | Final analytics, subsequent-events work, going-concern work, representations, sufficiency evaluation and review sign-off; each completed procedure needs a workpaper note or hashed local evidence metadata |
| Scope | Resolve each refusal or record a scope limitation | 6 unresolved items initially | None in the reconstructed case | Alternative procedures or an explicit reporting assessment |

The UI can therefore be exercised across every stage, but **neither bundled engagement
contains all evidence needed for a real audit**. Rockwood is strongest for AP structure,
controls and refusal behavior; Apollo is strongest for risk routing and multi-cycle
exceptions. The automated end-to-end test now builds a seven-file client engagement
(vendor, employee, PO, invoice, payment, bank and GL), adds a manual risk and control,
resolves Scope and reaches auditor-evaluation readiness. Field validation still requires
an independently authored engagement with financial statements, source documents,
approval evidence and completion work.

### Procedure coverage — before conclusions

Before the auditor works the finding queue, the Planning page compiles the supplied data
inventory against versioned procedure contracts. Each contract declares its objective,
cycle, assertions, required roles and fields, required policy values, evidence source,
denominator and limitations. The result is one of:

- `executable` — required data/policy is present; `execution_status` separately says
  whether the procedure completed or is newly `ready_to_run`;
- `partial` — the role exists, but required fields or an approved policy are missing;
- `blocked` — a required dataset/evidence role is absent; or
- `not_selected` — the auditor excluded it from this engagement and recorded why.

Selected partial or blocked procedures prevent Completion. A procedure may be excluded,
but an empty exclusion rationale is also a blocker. Missing datasets, fields and policies
are grouped into evidence requests showing exactly which procedures they unlock.

Each evidence request is now a durable engagement record with `open`, `requested`,
`received`, `validated`, `rejected` and `superseded` states. The Planning UI can upload
the original file into the local engagement evidence store (25 MB per file), where the
server computes SHA-256, records size/type/storage lineage and seals the upload event in
the shared decision trail. Received evidence does not unlock anything by itself. A
preparer must document the validation work, and a different reviewer must approve it.
Only then does the coverage compiler remove the satisfied dataset/field/policy gap. A
newly supported procedure becomes `ready_to_run`, not `completed`, and Completion remains
blocked until the procedure itself is executed. For a registered incremental executor,
the operable server now immediately performs that execution after approval. Before the
run it reopens the stored file, verifies the upload hash, maps the CSV into its canonical
role, and checks the contract's actual required fields. A wrong or incomplete approved
file therefore produces an `error` run rather than a false completion.

Incremental executors currently cover payment-to-bank clearing, payment-to-GL posting,
PO/invoice/goods-receipt matching, AP subledger-to-GL control-balance tie, split-payment
review using the approved threshold, and closed value-flow review. Each execution stores
an immutable run ID, engine/policy version, input hashes and mappings, population,
exception count and sealed finding receipts. New exceptions enter the same disposition
and SAD workflow as the original engagement findings. The run remains a Completion
blocker until a human reviewer records an approval or requests changes.

### Engagement review, reruns and locking

The Completion page now contains the engagement review register. Assign a preparer and a
different reviewer (with an optional engagement partner). Every ingested or incremental
source appears separately with its hash/fingerprint, row count, control total, mappings
and unmapped fields. Extraction must be approved for every source; transformation must
also be approved whenever noesi mapped or coerced the source into canonical fields. The
assigned preparer and reviewer identities are enforced across evidence, data and procedure
review records.

Procedure executions are immutable. The current run is only a pointer to the latest run;
`procedure_run_history` retains every prior sealed run ID, versions, inputs, findings and
separate reviewer decision. **Create superseding run** records who requested the rerun and
why, executes with a new rerun sequence, and links the replacement to the prior run. It
does not edit or delete the earlier work.

Once every readiness gate is clear, an assigned reviewer or partner can lock the
workpaper. The server hashes the complete pre-lock review snapshot and records the hash,
identity, time and reason in the decision trail. While locked, workflow decisions,
finding dispositions and evidence uploads are refused. Unlocking requires an assigned
reviewer/partner and reason, preserves the prior lock in `lock_history`, and marks new work
as superseding the locked snapshot.

### Independent field engagement

Field validation must use exports authored outside noesi and its demo/synthetic data.
Draft the manifest from the folder of exports (`python -m noesis.audit.field_intake
--draft <folder> --out manifest.json` — computes hashes, row counts and role guesses;
leaves every authorship/extraction claim blank and `external_to_noesi` false until a
human completes it) or start from `docs/field_engagement_manifest.template.json`, then
validate the completed manifest and source hashes with:

```powershell
.\.venv\Scripts\python.exe -m noesis.audit.field_intake .\field_engagement_manifest.json --out .\field_intake_receipt.json
```

The validator requires external preparer/organization/declaration, entity and period,
canonical role, source system, extraction method, covered dates and an exact SHA-256 for
every file. It then runs the production ingestion and reports mappings, omissions, rows
and control totals. See `docs/FIELD_ENGAGEMENT_INTAKE.md` for the pilot sequence.

Open the engagement UI from the validated manifest — not by re-passing raw CSVs:

```powershell
.\.venv\Scripts\python.exe -u -m noesis.audit.engagement_view --serve --manifest .\field_engagement_manifest.json
```

`--manifest` re-verifies every declared hash at serve time and refuses to start on any
mismatch, so what the UI shows is provably what intake verified. The intake receipt
travels into the workflow view and the sealed evidence packet.

### Stage 0 — Planning & materiality

> **In plain English.** Every audit starts by deciding **how big an error has to be
> before it matters**. That number is *materiality*. Set it high and you chase only large
> problems; set it low and you chase more. It is the yardstick the final opinion is
> measured against, so you set it first and it governs everything downstream. In the
> operable view, record the amount, benchmark/basis and rationale; those are audit
> judgments, not detector outputs.

> **Under the hood.** The top-bar materiality input drives three derived numbers —
> *performance materiality* (75%, a safety margin) and the *clearly-trivial* floor (5%) —
> and is threaded into the substantive ranking and the Summary of Audit Differences. The
> amount, basis and rationale persist in `engagement_workflow.json` and the decision is
> appended to the shared hash chain. In the studio, materiality remains a detector/ranking
> lever rather than the complete stage-workflow record.

**You decide:** overall materiality. On Rockwood we use **$5,000** in the examples below.

### Stage 1 — Risk assessment

> **In plain English.** Before testing anything, decide *where* the statements are most
> likely to be materially wrong — which accounts, and which **assertions** (management's
> implicit claims: that recorded transactions really *occurred*, that everything that
> happened is *complete*, that amounts are *accurate*, that things landed in the right
> *period*). Screening analytics point the flashlight. These are **advisory** — they
> direct attention; they are never exceptions on their own.

> **Under the hood.** Verdicts whose class is `risk` land here and remain advisory —
> never accumulated into the SAD. For every routed item the UI persists a risk level,
> planned response and rationale, then separately persists the overall stage status and
> conclusion. Apollo currently routes ten signals: confirmation non-response, unusual
> journal entries, gross-margin/DSO/allowance analytics, current-ratio movement and
> inventory turnover. Rockwood routes none, so its Risk page contains the stage conclusion
> but no item cards. Benford and live SEC screens exist in other entry points; they are not
> automatically merged into every engagement-view run.

**You decide:** which cycles/assertions are higher-risk and the audit response. A high or
significant risk without a response blocks Completion. Use **Add auditor-identified risk**
for risks not produced by a detector; these records carry description, cycle/account,
assertion, level, response and rationale, and can be archived without deleting the trail.
For AP/client engagements, high and significant risks must also link to at least one audit
procedure; narrative text alone is not treated as execution.

### Stage 2 — Internal controls

> **In plain English.** Understand the controls the client relies on — chiefly
> **segregation of duties** (the person who creates a payment shouldn't also approve it)
> and **authorization** (every payment traces to an approver). If controls are strong you
> can test less substantively; if weak, you test more.

> **Under the hood.** Verdicts with class `control` land here. Rockwood now produces one
> population-level `CONTROL_OBSERVATION`: all 5,241 payments with observed creator and
> approver fields have the same actor in both fields. The UI requires separate judgments
> for design, implementation, operating effectiveness and reliance. Reliance is blocked
> unless all three supporting results are effective/implemented. This observation still
> needs field-semantics validation, walkthrough evidence and consideration of compensating
> controls. **Roadmap (math-for-audit §G):** a literal ZFC engine could test whether a
> supplied set of control policies is mutually satisfiable, but policy ingestion and
> evidence linkage should precede that engine.

**You decide:** the control assessment and whether reliance is justified. Rockwood
populates this phase; Apollo currently does not. An empty Apollo Controls page is therefore
a data/example limitation, not a dead control. Use **Add auditor-identified control** to
record controls learned from narratives and walkthroughs; manual controls participate in
the same reliance gate and can be archived without erasing their history.

### Stage 3 — Substantive testing (the heart)

> **In plain English.** This is where you actually prove the numbers. noesi's difference:
> instead of pulling a **sample** of, say, 40 payments, it tests the **entire population**
> structurally, then hands you a short queue of the ones that don't hold together —
> ranked by how much money is at risk.

**What the tool shows, in order:**

**(a) Full-population triage — cleared vs research.**

> **In plain English.** For every disbursement, does the paper trail connect end to end —
> purchase order → voucher → payment — and do the amounts and dates agree? On Rockwood:
> **5,232 of 5,241** payments clear this first chain test (99.83%); **9** enter its
> research queue. Other structural and referential detectors run alongside it, so the
> unified Rockwood file initially has **37** non-AGREE substantive items to disposition,
> not only those nine triage rows.

> **Under the hood.** Each disbursement is a *composition* `PO → voucher → payment` in a
> categorical `Category` (`KOMPOSOS-V-base/core/category.py`). One multi-source
> breadth-first pass (`CategoryGraph.reachable_from`, O(V+E)) decides whether the
> composite **closes** (the chain exists); audit-owned coherence (`triage._coherence_issues`)
> decides whether it **commutes** (amounts within tolerance, dates in order). The cleared
> set is sealed as one batch receipt; the rest become a research queue. This is the moat:
> a *transitive* break — a payment whose voucher has **no PO** — is caught by composition
> even though no single-table foreign-key check sees it. (On Rockwood, 8 of the 9 are
> single-hop breaks; the 9th is exactly this transitive case.)

**(b) The research queue, ranked by believed dollars at risk.**

> **In plain English.** Auditors drown in exception lists. noesi ranks the queue by
> *how much money × how much we believe the concern*, so the biggest, most-credible items
> are on top. Set materiality and each row is flagged **material** or **immaterial alone**.
> On Rockwood at $5,000: the top vendor carries ~$12k of missing-document exposure at
> near-certain belief; a $495 item with high belief correctly sinks to last.

> **Under the hood.** Per entity, **exposure** = the sum of its findings' amounts, folded
> through KOMPOSOS's **additive quantale** `([0,∞), +, 0)`; **belief** = the
> Dempster–Shafer fused value (see Part 3) or a discounted single-detector proxy; **risk =
> exposure × belief** is the sort key (`noesis/audit/ranking.py`). The order is
> materiality-independent; only the material/immaterial split moves with the lever. It is
> an *ordering overlay* — it invents no findings and cites the existing sealed receipts.

**(c) Closure and recompute.** Three-way match extended through bank and GL when the
client supplies them (`noesis/audit/closure.py`), cutoff (dates follow chain order), and
recomputed amounts — all full-population, deterministic, refusing what the data can't
support.

**You decide:** disposition each exception — *cleared*, or a misstatement (*adjusted* by
the client / *unadjusted*), *waived* only below clearly trivial, or *follow-up*. Completion
stays blocked while any monetary candidate or substantive structural item is undisposed or
still in follow-up. An ORPHAN/evidence gap is not automatically called a misstatement.

### Stage 4 — Completion & reporting evaluation

> **In plain English.** Step back and weigh everything. The Summary of Audit Differences
> adds the unadjusted monetary candidates and compares them with materiality, but that is
> only one completion input. The system does not turn a low SAD total into an opinion. It
> remains blocked until the earlier stages, substantive queue, scope items and completion
> procedures are resolved. The final result is **ready for auditor evaluation**, not “audit
> opinion issued.”

> **Under the hood.** The **Summary of Audit Differences** (`disposition.summary_of_differences`)
> accumulates every dollar exception dispositioned `unadjusted`, compares the total to
> overall materiality, but refuses a SAD conclusion while candidate misstatements remain
> open or an above-trivial waiver is invalid. `workflow.readiness` then checks materiality,
> Risk and Controls stage completion, risk responses, supported control reliance, all
> selected-procedure executability and execution, evidence review, justified exclusions,
> substantive dispositions,
> Scope, an intact decision trail, and six confirmations:
> final analytical review, subsequent events, going concern, management representations,
> evidence sufficiency and engagement review. The evidence packet carries this same
> readiness result, so its workpaper cannot silently disagree with the UI. A completed
> procedure must have either a workpaper reference/conclusion or attached local-file
> metadata. Completion-check attachments remain hash-only references. Files attached to
> an evidence request are instead copied into the local engagement evidence store, hashed
> again by the server, and linked to the request and decision trail.

**You decide:** whether sufficient appropriate evidence supports the reporting conclusion
and, where applicable, the opinion. The software only supplies a candidate reporting
implication for the auditor to evaluate.

### Alongside — Forensic & fraud

> **In plain English.** A financial-statement audit is not a fraud investigation, but the
> same graph reveals **concealment structure**. This track surfaces *leads* for
> investigation — never accusations — framed by the **fraud triangle** (pressure,
> opportunity, rationalization). It looks for structure ordinary error would never make:
> shell vendors, money loops, pass-through conduits.

> **Under the hood.** Fraud-pattern findings are split out of substantive by mechanism:
> **shell/duplicate vendors** via a Yoneda relational fingerprint, **round-trips/lapping**
> via directed amount/time cycles (and persistent homology), **conduits** via
> Ollivier–Ricci curvature, and **fused entity concerns** via Dempster–Shafer. Each is
> capped so it can never be a "proved" fraud — a lead with context, not a verdict. On
> Rockwood the 9 scattered research items fuse to **4 vendor-level concerns** ranked by
> belief, each annotated with clean-history *conflict*. Maturity is labelled honestly:
> shells/round-trips are built or ready; Ricci conduits are *deferred as forcing* until a
> labelled case rewards them (see the math-for-audit map).

### Alongside — Scope & refusals

> **In plain English.** An honest audit states plainly what it *could not* conclude. noesi
> treats "we can't check X" as a first-class, sealed result — a scope limitation — never a
> quiet omission.

> **Under the hood.** Refusals carry the same receipt discipline as findings. On Rockwood:
> payment→GL coherence and bank clearing are refused (no GL/bank tables supplied); the
> subledger→GL balance tie is *always* refused (it needs AP-control balances that aren't in
> the export); native ACL binary columns are listed, not silently skipped.

The operable Scope page lets the auditor mark each item `resolved` (for example, after an
alternative procedure) or `scope_limitation`, with a conclusion note. Unresolved items
block Completion; recorded limitations route the final readiness result to reporting
consideration.

**You decide:** whether the alternative work resolves the gap and, if not, the reporting
effect of the scope limitation.

---

## Part 3 — The engine room

The concepts that make the stages work. Each is useful to understand once; you don't need
them to run an engagement.

### 3.1 The dual-engine honesty backbone

> **In plain English.** noesi checks a claim two independent ways and reads their
> *agreement* as the verdict. If both the structure and the logic support it, that's
> strong. If one supports it and the other doesn't, that *tension* is itself the finding —
> the disagreement is information, not noise.

> **Under the hood.** This is KOMPOSOS's CAT-over-ZFC architecture: a **categorical**
> engine (structure) and a **set-theoretic/logical** engine (ZFC) each judge a claim, and
> the delta is read as **AGREE / ORPHAN (logic yes, structure no) / HOLLOW (structure yes,
> logic no) / REJECT**. noesi's `SeamVerdict` vocabulary is the audit-facing form of this
> table (see Part 4). Today noesi reasons structurally and names the logical half by
> analogy; wiring ZFC as a *literal* second engine is the biggest roadmap item.

### 3.2 SeamVerdict — the sealed receipt

> **In plain English.** Every result is a small tamper-evident record: what was checked,
> the verdict, the evidence, the source rows, and a fingerprint. Change one character of
> the evidence and the fingerprint changes — so anyone can tell it wasn't edited after the
> fact.

> **Under the hood.** `SeamVerdict(domain, key, verdict, policy, sources, score, reason,
> evidence)` with `receipt_id = SHA-256` over canonical JSON of its content
> (`noesis/seam/verdict.py`). Dispositions are appended to a **hash-chained trail**
> (`noesis/audit/trail.py`) so the sequence of human decisions is itself tamper-evident.

### 3.3 Composition — "does the paper trail connect?"

> **In plain English.** The core question of substantive testing: does each transaction's
> chain of documents actually link up, all the way through? A category is just the right
> tool for "chains that must connect."

> **Under the hood.** Category theory's primitive operation is *composition*: if `A→B` and
> `B→C` exist, so does `A→C`. A payment is legitimate iff `PO → voucher → payment (→ bank →
> GL)` composes. `find_paths` / `reachable_from` answer this in one graph pass instead of
> bespoke join code, and — crucially — they see **transitive** breaks that per-table checks
> miss. (Math-for-audit §B.)

### 3.4 Dempster–Shafer fusion — combining weak clues honestly

> **In plain English.** Suppose three different checks each mildly suspect the same vendor.
> Adding their scores would fake certainty. Dempster–Shafer instead combines them into a
> belief *range* and — importantly — measures **conflict**: if the vendor also has a long
> clean history, that contradiction is surfaced, not buried. It distinguishes "no evidence"
> from "contradictory evidence," which a single probability can't.

> **Under the hood.** Each detector puts mass on `{CONCERN}` (discounted by its
> reliability); Dempster's rule combines them into a **belief / plausibility interval** and
> a **conflict degree K** (`categorical/dempster_shafer.py`, driven by
> `noesis/audit/fusion.py`). A benign source (the entity's *other* disbursements composing
> cleanly) puts mass on `{BENIGN}` so conflict is real. The result is capped — fusion can
> raise a `STRUCTURAL_ANOMALY` or an `AMBIGUOUS` flag, **never** a proved exception.

### 3.5 The materiality quantale — dollars add, confidence multiplies

> **In plain English.** Along a chain, money at risk *adds up*; confidence *multiplies*
> (each uncertain step makes the whole less certain). Ranking by "dollars × belief" is just
> putting those two together into one "believed dollars at risk" number.

> **Under the hood.** Exposure folds through the **additive quantale** `([0,∞), +, 0)`;
> belief is the multiplicative/DS quantity. `risk = exposure × belief`
> (`noesis/audit/ranking.py`, math-for-audit §F). Quantale-weighted paths are the
> principled home for materiality-as-path-algebra.

### 3.6 The Yoneda fingerprint — "same dealings, same entity"

> **In plain English.** Two vendors that transact with the same counterparties, for the
> same amounts, approved by the same people, are probably the same entity wearing two
> names — a classic shell/alias tell. noesi fingerprints each entity by *who it deals with
> and how*, and compares fingerprints.

> **Under the hood.** The Yoneda lemma: an object is determined by its profile of
> morphisms (`y(A) = Hom(-, A)`). Two nodes with isomorphic relational profiles are the
> same object. In practice the score reduces to a weighted Jaccard over the relational
> fingerprint — kept as honest *provenance* for twin candidates, not oversold as a unique
> signal (`noesis/audit/structural.py`, math-for-audit §A).

### 3.7 Triage as energy routing — cheap first, expensive only when needed

> **In plain English.** You don't spend equal effort on every transaction. Cheap checks
> clear the 99% that obviously hold together; expensive analysis runs only on the handful
> that resist. That's what makes whole-population testing *affordable*.

> **Under the hood.** This is COG's energy-routed refinement: a claim's "energy" (novelty,
> path-resistance, contradiction) decides how far up the tiers it escalates. In noesi the
> `routing` map records `komposos_invoked / candidates / escalated` so the cost story is
> auditable (math-for-audit §I).

---

## Part 4 — Reference

### 4.1 Verdict vocabulary (`SeamVerdict`)

| Verdict | Plain meaning | When |
|---|---|---|
| **AGREE** | The two views agree; the thing holds together | a cleared batch, a passing check |
| **TENSION** | Something is off but not a hard contradiction | a structural anomaly, a weak fused concern |
| **CLASH** | A direct contradiction (e.g. amounts disagree) | a proved dollar exception |
| **ORPHAN** | Expected but missing — logic says it should exist, structure doesn't show it | a payment with no observed voucher/PO |
| **AMBIGUOUS** | Detectors materially disagree; inconclusive | high-conflict fusion |
| **ERROR** | The procedure itself failed | tooling/parse failure |

### 4.2 Finding classes (the audit meaning of a verdict)

`PROVED_EXCEPTION` · `STRUCTURAL_ANOMALY` · `EXPECTED_BUT_MISSING` · `CONJECTURE` ·
`CONTROL_OBSERVATION` · `COMPOSES` (cleared) · `REFUSAL` (scope limitation). These tag
*what kind of thing* a verdict is; the exception/advisory wall runs between a proved
monetary exception and evidence gaps, risks, controls and structural signals.

### 4.3 Commands

```powershell
# operable engagement view (the stage UI) — dispositions + SAD + trail, local-only
python -m noesis.audit.engagement_view --serve
python -m noesis.audit.engagement_view --apollo --serve # risk-heavy teaching engagement

# studio: move a lever, the detectors re-run and re-seal
python -m noesis.audit.studio [--gl client_ledger.csv]

# the materiality-ranked research queue on the terminal
python -m noesis.audit.ranking --materiality 5000

# work a client's multi-file engagement in the operable stage UI
python -m noesis.audit.engagement_view --company X --fye 2025-12-31 \
    --vendors v.csv --employees employees.csv \
    --purchase-orders po.csv --vouchers inv.csv --payments pay.csv \
    --bank bank.csv --gl gl.csv --serve

# ingestion-only JSON coverage report, when the UI is not needed
python -m noesis.audit.engagement_ingest --company X --vendors v.csv \
    --purchase-orders po.csv --vouchers inv.csv --payments pay.csv \
    --bank bank.csv --gl gl.csv --out client_report.json

# export Rockwood using the persisted workflow state (or pass --acl PATH)
python -m noesis.audit.evidence_packet --workpaper wp.html
# --materiality N is a legacy SAD-display override; it does not replace the
# persisted Planning decision used by workflow readiness.

# run the tests (verified 16 July 2026: 206 passed)
python -m pytest -q --basetemp .pytest_tmp
```

### 4.4 File map (where each thing lives)

| Concern | Module |
|---|---|
| Sealed verdict envelope | `noesis/seam/verdict.py` |
| Ingest ACL / GL / multi-file client | `noesis/audit/rockwood.py`, `gl.py`, `engagement_ingest.py` |
| Composition triage (cleared vs research) | `noesis/audit/triage.py` |
| Dempster–Shafer fusion | `noesis/audit/fusion.py` |
| Materiality-weighted ranking | `noesis/audit/ranking.py` |
| Bank/GL closure (3-way, cutoff) | `noesis/audit/closure.py` |
| Structural detectors (twins, cycles) | `noesis/audit/structural.py` |
| Process classification (cycle×assertion×phase×class) | `noesis/audit/unified.py` |
| Procedure contracts, coverage compiler + evidence requests | `noesis/audit/procedures.py` |
| Approved-evidence parsing + incremental procedure execution | `noesis/audit/procedure_execution.py` |
| Team/source approvals, run-review overlay + snapshot identity | `noesis/audit/review.py` |
| Independent external-evidence manifest validator | `noesis/audit/field_intake.py` |
| The stage UI | `noesis/audit/engagement_view.py` |
| Persisted stage decisions + readiness gates | `noesis/audit/workflow.py` |
| Levered control panel | `noesis/audit/studio.py` |
| Disposition + hash-chained trail | `noesis/audit/disposition.py`, `trail.py` |
| Evidence packet / workpaper | `noesis/audit/evidence_packet.py` |
| Independent-validation harness | `noesis/audit/validation.py` |
| The vendored categorical math | `KOMPOSOS-V-base/` (see `docs/KOMPOSOS_MATH_FOR_AUDIT.md`) |

---

## Part 5 — Honesty & limits (read this)

> **In plain English.** The most important part of the manual: what noesi does **not**
> claim.

- **It is not an opinion.** noesi produces evidence and findings; a licensed auditor forms
  the opinion. "Ready for auditor evaluation" means the workflow gates are satisfied, not
  that an opinion has been issued. "Cleared" means *structurally coherent*, not *audited
  clean*.
- **Receipts are tamper-evident, not authenticated.** A content hash proves the evidence
  wasn't changed after sealing. It does not prove the source file was genuine, complete, or
  signed by a person at a time. Signing and timestamping are future controls.
- **No accuracy is claimed on self-authored data.** The Rockwood numbers are *development
  evidence*: they prove the mechanism works and doesn't regress, not field accuracy. A real
  precision/recall number requires an **independently authored** case on a **new**
  engagement, then replication — the harness in `noesis/audit/validation.py` enforces the
  independence gate (it will *refuse* to score a same-author run).
- **The examples are complementary, not complete.** Rockwood exercises AP controls,
  substantive structure and refusals; Apollo exercises routed risks and multi-cycle
  exceptions. Neither includes all real-world planning, control, source-document and
  completion evidence. Client role CSVs now load directly into the operable stage UI, but
  the bundled examples remain development/teaching data rather than field validation.
- **A saved note or completion confirmation is a human assertion.** It is hash-chained and
  reviewable. Completion now requires a workpaper note or SHA-256 metadata for selected
  local evidence, but that digest is not authentication, a reviewer signature, or proof
  that the referenced file is sufficient and appropriate.
- **Fraud leads are leads.** The forensic track surfaces structure worth investigating. It
  never alleges fraud; every such finding is capped below "proved."
- **Some math is deferred, honestly.** Ricci curvature and persistent homology run but were
  *deferred as forcing* — a directed amount/time cycle was more specific for the round-trip
  case. The tool labels maturity rather than dressing up a weak signal.
- **Local-first is an architecture boundary, not a blanket network guarantee.** Audit
  servers bind to `127.0.0.1`, MCP uses stdio and exports are local sealed files. Live SEC
  screening contacts EDGAR, and a connected AI host may have its own data path.

---

## Glossary

*Plain first, then the technical hook.*

- **Materiality** — how big an error must be to matter. *Technical:* the FS-level threshold
  used in the auditor's evaluation; performance = 75%, clearly-trivial = 5%.
- **Assertion** — a claim baked into the numbers (it occurred, it's complete, it's
  accurate, it's in the right period). *Technical:* tagged by `unified._assertion_of`; a
  review aid, not an opinion.
- **Substantive testing** — directly proving the numbers. *Technical:* tests of details +
  analytics; here, full-population structural coherence + recompute.
- **Composition** — does the document chain connect end to end. *Technical:* categorical
  morphism composition; `reachable_from` over the evidence graph.
- **Belief / plausibility / conflict** — how much we credit a concern, the upper bound, and
  how much the clues disagree. *Technical:* Dempster–Shafer mass functions and Dempster's
  rule; conflict degree K.
- **Exposure / risk score** — dollars at stake, and dollars weighted by belief. *Technical:*
  additive-quantale fold × DS belief.
- **Verdict (AGREE/TENSION/CLASH/ORPHAN/AMBIGUOUS/ERROR)** — the shape of a finding.
  *Technical:* `SeamVerdict.verdict`; audit-facing form of the CAT-vs-ZFC delta.
- **Disposition** — the auditor's decision on a finding (cleared / adjusted / unadjusted /
  waived / follow-up). *Technical:* persisted and sealed into the hash-chained trail.
- **Summary of Audit Differences (SAD)** — the schedule of uncorrected misstatements vs
  materiality; an input to completion, not an opinion. *Technical:*
  `disposition.summary_of_differences`, gated by `workflow.readiness`.
- **Procedure contract** — the versioned declaration of what one audit procedure needs and
  what it can conclude. *Technical:* `procedures.ProcedureContract` compiled against the
  engagement's canonical role/field inventory.
- **Evidence request** — a missing dataset, field or policy grouped by the procedures it
  would unlock, with a durable request/receive/validate/review lifecycle. *Technical:*
  deterministic output of `procedures.evidence_requests`, overlaid by workflow state and
  compiled through `procedures.apply_evidence_lifecycle`.
- **Refusal / scope limitation** — a procedure the data couldn't support. *Technical:* a
  first-class `REFUSAL`, sealed like any finding.
- **Receipt / seal** — the tamper-evident fingerprint of a finding. *Technical:* SHA-256
  over canonical JSON; chained across dispositions.

---

*Companion documents: `docs/KOMPOSOS_MATH_FOR_AUDIT.md` (the full math-family map),
`SESSION_HANDOFF.md` (build state), `docs/AUDIT_SYSTEM_VALUE_AND_ROADMAP.md` (market
thesis). This manual describes noesi as built; where a capability is roadmap, it says so.*
