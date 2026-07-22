# Audit system: real-world value thesis and product roadmap

Date: 2026-07-13
Implementation checkpoint: 2026-07-17

## Current implementation checkpoint

The core wedge described below is now operating, not merely proposed:

- versioned AP/control/closure procedure contracts compile the supplied canonical
  roles and fields into `executable`, `partial`, `blocked`, or `not_selected` coverage;
- missing datasets, fields and policy values generate grouped evidence requests tied to
  the procedures they unlock; requests persist through open/requested/received/validated/
  rejected/superseded states;
- original evidence uploads are stored locally with server-verified SHA-256 and sealed
  lineage; validated support requires documented preparation and approval by a different
  reviewer;
- approved evidence recompiles coverage, but a newly supported procedure is marked
  `ready_to_run` rather than falsely completed; registered deterministic executors then
  verify the stored hash and mapped fields and run against the existing engagement data;
- incremental bank, GL, receiving, AP-control-balance, split-payment and value-flow runs
  persist engine/policy versions, population, input lineage, exception receipts and
  independent run review;
- engagement preparer/reviewer/partner assignments govern evidence, data and procedure
  review; every source requires extraction and, where applicable, transformation approval;
- reruns append immutable versioned history and explicit supersession instead of replacing
  prior work; ready workpapers lock to a sealed snapshot and controlled unlocks preserve
  the earlier lock record;
- an external field-intake manifest validator rejects demo provenance, incorrect hashes,
  missing extraction metadata and unknown/duplicate canonical roles; a `--draft` helper
  drafts a manifest from a folder of exports (hashes/rows/role guesses only, authorship
  left blank so it cannot manufacture independence);
- `engagement_view --serve --manifest <json>` opens a field engagement through that
  validator, serving only hash-verified files and refusing on any mismatch, with the
  intake receipt carried into the workflow view and the sealed evidence packet;
- client vendor/employee/PO/voucher/payment/value-flow/bank/GL CSVs open directly in the
  operable engagement UI with source hashes, row counts and control totals;
- risks can link to planned procedures, and high/significant AP risks without a procedure
  link block Completion;
- selected blocked/partial procedures block Completion; exclusions require rationale;
- risk, control, substantive, scope and completion judgments persist in a hash-chained
  trail, and the workpaper exports the same coverage/readiness state; and
- the repository suite is green at **206 tests**, and the implemented system is committed
  on branch `materiality-ranking`.

The next milestone is no longer another internal feature family. It is an **independently
authored field engagement with external auditor review**, using the supplied intake
manifest and real source-system exports. Findings from that pilot should determine the
next engineering work. The older “current readiness” statements later in this document
are retained as the original product assessment and should be read through this checkpoint.

## Executive verdict

There is a plausible real product here, but it is not "another AI audit
platform" and it is not yet a market-ready whole-company audit engine.

The most credible product is an **evidence-aware procedure workbench**:

> Give it the accounting exports and supporting evidence available for an
> engagement. It tells the user which procedures are actually executable,
> which are not, exactly what evidence is missing, runs only supportable
> procedures, and produces a replayable evidence packet for every exception
> and every refusal.

That is a better thesis than selling generic anomaly detection. Full-population
testing, duplicate detection, Benford analysis, configurable rules, risk
scoring, dashboards, evidence links, audit trails, automated requests, and
continuous monitoring are already offered by mature vendors. The current
system should not claim those as novel.

The potentially differentiated combination is:

1. **Coverage before conclusions.** A procedure-by-procedure declaration of
   what can be tested from the supplied fields and evidence, what cannot, and
   why. "No finding" must never silently mean "clean" when the procedure was
   not executable.
2. **Refusal as a first-class result.** Missing counterparts, unsupported
   schemas, off-policy cases, and ambiguous joins produce explicit ORPHAN,
   AMBIGUOUS, or ERROR records rather than invented agreement.
3. **Portable proof packets.** Every result can carry source file digests, row
   locators, mappings, policy and software versions, parameters, compared
   values, rationale, and a deterministic content identifier. The packet
   should remain inspectable outside this product.
4. **Runnable detector validation.** Each procedure can ship with labeled
   cases, negative controls, injected anomalies, and precision/recall and
   dollar-impact scoreboards that the customer can rerun after changing a
   policy.

The public product material reviewed for this assessment shows portions of
these ideas in other products. Fieldguide, for example, advertises evidence
completeness/readiness review and missing-item flags. Caseware IDEA provides
repeatable analytics and run history. DataSnipper links testing to source
documents. Therefore, this document does **not** claim that any single feature
has never been built. The opportunity is to make procedure executability,
honest refusal, portable provenance, and falsifiable validation one simple,
coherent workflow. That narrower claim still requires customer and competitor
validation.

### Would anyone want it?

**As the repository exists today:** mainly researchers, developers, and a
small number of technical design partners. It lacks production ingestion,
workflow, security controls, review/sign-off, and real-engagement validation.

**As a focused product:** probably yes, if it starts with a narrow,
money-linked use case and proves low review burden on real books. The best
initial buyer is a small or mid-sized internal audit team, controller,
government payment-review group, or boutique advisory firm that receives messy
exports and cannot justify a large enterprise platform. The best initial job
is accounts-payable evidence coverage and recovery review, not issuance of an
audit opinion.

The commercial hypothesis is not yet proven. Five to ten structured customer
interviews and at least three real-data pilots should precede major UI
investment.

## What the system actually provides today

### Whole-company-shaped audit benchmark

The noesis.audit package runs deterministic procedures over a reconstructed
engagement covering:

- revenue cutoff, returns, allowance, prepaid amortization, and confirmations;
- inventory obsolescence, receiving cutoff, and physical-to-perpetual counts;
- payables, trial-balance/subledger ties, payroll, fixed assets, financing, and
  bank reconciliation;
- journal-entry risk screening, analytical review, and Benford screening; and
- canonical JSON verdict records.

It finds all 17 seeded deterministic exception targets in the local
reconstruction with no seeded exception false positives, and surfaces the one
seeded advisory target. That is useful as a mechanism and regression test. It
is **not field accuracy**: the engagement is locally reconstructed, the labels
are known to the benchmark author, and the repository does not establish
provenance to a licensed audit casebook.

### Accounts-payable recovery engine

The noesis.ap package detects canonicalized duplicate invoices, possible split
payments, invoice amounts above purchase orders, high-value payments without
purchase orders, and payments without goods receipts.

On its synthetic injected-leak benchmark it reports 0.99 precision, 1.00
recall, and USD 758,245 of seeded value found versus USD 56,333 for its simple
control. This proves that the implementation detects its own defined cases. It
does not establish expected recovery on a customer's ledger.

One official ACL tutorial CSV has also been run through the generic AP reader:
735 positive payments loaded, one negative reversal skipped, and no candidates
under the default amount/date policy. Stronger procedures correctly could not
run because invoice, PO, and receipt fields were absent. That run is more
valuable than a manufactured alert because it exposes the product opportunity:
the user needs an intelligible statement of **what was and was not tested**.

### Architectural assets

The common SeamVerdict vocabulary distinguishes:

- AGREE: compared evidence corroborates;
- TENSION: review signal, not a proved exception;
- CLASH: compared records cannot all agree under the named policy;
- ORPHAN: one required side is absent;
- AMBIGUOUS: multiple plausible alignments prevent a defensible comparison; and
- ERROR: the procedure could not execute reliably.

Verdicts have deterministic SHA-256 content identifiers. They are
content-addressed, not digitally signed, independently timestamped, immutable,
or proof that source data was authentic. Production claims must preserve that
distinction.

## Market reality

The market is crowded across four adjacent categories.

| Category | Representative capabilities | Implication |
|---|---|---|
| Audit analytics | Caseware IDEA imports many formats, tests full populations, finds gaps and duplicates, provides packaged tests, automation, dashboards, and run history. MindBridge provides configurable, explainable transaction risk. | Generic analytics, rules, anomaly detection, and repeatability are table stakes. |
| Audit and GRC workflow | Diligent HighBond, AuditBoard, and Workiva cover workflow, monitoring, evidence collection, versioning, remediation, reporting, and sign-off. | A general audit-management suite would compete with mature systems of record. |
| Evidence automation | DataSnipper cross-references evidence inside Excel. Fieldguide advertises end-to-end testing plus evidence readiness and missing-item checks. | "We link evidence" and even "we find missing evidence" are not unique claims. |
| AP and spend monitoring | AppZen and Oversight analyze invoices, POs, payments, vendors, documents, and policy violations, including duplicates. | AP is an attractive ROI wedge, but a contested destination market. |

Examples supporting this assessment:

- [Caseware IDEA](https://www.caseware.com/us/products/idea/) describes
  full-population testing, anomaly/gap/duplicate detection, many import
  sources, scheduled routines, and run history.
- [MindBridge](https://www.mindbridge.ai/platform/) describes deterministic and
  explainable control points, risk scoring, and large-scale transaction
  analysis.
- [DataSnipper Excel Agents](https://www.datasnipper.com/product/excel-agents)
  describes traceable, review-ready evidence and transparent execution inside
  Excel.
- [Fieldguide](https://www.fieldguide.io/) describes evidence readiness review,
  missing-item detection, testing, documentation, and request management.
- [Diligent HighBond](https://www.diligent.com/landing/audit-quick-start/)
  describes end-to-end audit management, analytics, and continuous monitoring.
- [AuditBoard's analytics overview](https://auditboard.com/blog/playbook-how-ai-and-analytics-can-scale-your-audit-program)
  describes full-population testing, automated evidence collection/testing,
  continuous auditing, workflow certification, and version control.
- [Oversight P2P monitoring](https://www.oversight.com/ai-p2p-compliance-control)
  describes continuous analysis of invoices, POs, payments, vendors,
  approvals, master data, and supporting documents.
- [AppZen](https://www.appzen.com/) describes AP processing and spend auditing,
  including duplicate detection and policy enforcement.

This is a review of public product material, not exhaustive feature-level
access to every competitor. Absence from a marketing page is not proof that a
capability does not exist.

## What is not differentiated

The following messages should be removed from any future pitch unless tied to
a more specific, verified advantage:

- "We audit 100 percent of transactions."
- "We use AI to find anomalies."
- "We detect duplicate invoices and split payments."
- "Every finding has an audit trail."
- "The rules are configurable."
- "The system runs continuously."
- "It creates dashboards and reports."
- "It links findings to source documents."
- "It is explainable."
- "It is hot-swappable."

All are either established market features or implementation details. The
microkernel and CLASH/DRIFT architecture may help engineering quality, but
buyers pay for reduced review effort, defensible evidence, recovered money,
coverage, or faster completion.

## Ranked value hypotheses

Scores are preliminary product judgment, not customer research.

| Value hypothesis | Customer pain | Relative differentiation | Current readiness | Time to demonstrate | Verdict |
|---|---:|---:|---:|---:|---|
| Procedure executability and evidence-coverage map | High | Medium | Low-medium | Short | Best core wedge |
| Explicit refusals and missing-counterpart request list | High | Medium | Medium concept, low productization | Short | Build with coverage map |
| Portable, replayable source-to-verdict packet | High in regulated review | Medium | Medium | Medium | Strong supporting moat |
| User-runnable detector benchmark and controls | Medium-high for methodology owners | Medium-high | Medium | Short | Potentially distinctive |
| AP recovery findings | High and measurable | Low | Medium | Short | Best entry use case, not moat |
| Whole-company audit automation | High | Low in crowded market | Low | Long | Defer |
| Continuous monitoring | Medium-high | Low | Low | Long | Later only |
| General no-code procedure builder | Medium | Low-medium | Low | Long | Do not build first |

### 1. Procedure executability: the strongest thesis

Every procedure should publish a machine-readable contract:

- objective and financial-statement assertion;
- required datasets, fields, keys, periods, and units;
- required independent evidence and its expected source;
- acceptable mappings and transformations;
- policy version and adjustable parameters;
- conditions that yield AGREE, TENSION, CLASH, ORPHAN, AMBIGUOUS, or ERROR;
- tests and benchmark performance; and
- known limitations.

When files arrive, the system "compiles" the engagement against these
contracts. The result is a coverage matrix before any exception list:

| Procedure | Data/evidence status | Executable? | Meaning |
|---|---|---:|---|
| Canonical duplicate payment | vendor, invoice, amount, payment ID present | Yes | Run and report population covered |
| Three-way match | PO and receipt absent | No | ORPHAN; request PO and receipt evidence |
| Split-payment review | vendor, date, amount present; approval threshold supplied | Yes, review-only | TENSION candidates, not proved evasion |
| Bank reconciliation | bank statement absent | No | ORPHAN; ledger alone cannot corroborate cash |

This does not replace an auditor's evaluation of evidence. It gives that
evaluation a concrete starting artifact. PCAOB AS 1105 requires sufficient,
appropriate evidence and evaluation of the accuracy, completeness, relevance,
and reliability of information used. AS 1215 requires documentation of the
procedures performed, evidence obtained, and conclusions reached. The product
can support those responsibilities; it cannot certify compliance by itself.

### 2. Refusal receipts: make absence visible

Most analytics products naturally emphasize findings. This system should make
non-results equally reviewable:

- the procedure did not run because a field was missing;
- the population could not be reconciled to a control total;
- the purported independent source was derived from the same ledger;
- multiple records matched and the join was ambiguous;
- a threshold or fiscal period was not approved;
- source provenance was insufficient; or
- the procedure ran over only part of the intended population.

The immediate deliverable is a generated evidence-request list tied to
procedures and assertions. The value is not merely honesty as a philosophy; it
is less back-and-forth, fewer accidental coverage gaps, and a reviewer-visible
record of unresolved limitations.

### 3. Portable proof packets

The current receipt is a useful seed but too thin for production. Receipt
version 2 should include:

- engagement and run identifiers;
- source file SHA-256 digests and ingestion timestamps;
- source-system identity and extraction/query notes;
- original row locators and normalized record identifiers;
- schema mapping and transformation history;
- procedure, policy, and software versions;
- materiality, threshold, date-window, and tolerance snapshots;
- both sides of the comparison and computed intermediate values;
- coverage denominator and excluded records;
- verdict, reason, known limitations, and follow-up status;
- preparer/reviewer identity and timestamps; and
- optional digital signature or external witness.

A hash detects later changes to a known packet. It does not prove who created
the packet, when it existed, or whether the source was complete. Signatures,
access controls, retention, and extraction controls belong in later security
work.

### 4. Detector assurance lab

The existing scoreboards point toward a useful product feature: policy owners
should be able to change a threshold and immediately see its effect on labeled
cases and controls.

For each procedure, show:

- true and false positives and negatives;
- precision, recall, and review volume;
- confirmed dollars found and dollars missed;
- performance by entity, vendor, period, and data-quality tier;
- a simple/naive control comparison;
- sensitivity to each adjustable policy parameter; and
- the exact benchmark version.

This is especially useful when a flexible UI makes policy changes easy. A
no-code rule editor without a validation harness can make weak methodology
easier to deploy. Flexibility should therefore be bounded by typed inputs,
approval, versioning, and regression tests.

## Recommended initial product

### Product concept

**AP Evidence Coverage and Recovery Workbench**

This is a working description, not a brand recommendation.

### One-sentence pitch

Upload a payment export and whatever invoice, vendor, PO, receipt, approval,
and bank evidence you have; the workbench shows what can be tested, runs the
supportable procedures, identifies recoverable exceptions and review items,
and exports a replayable packet plus a precise request list for everything it
could not test.

### Why AP first

- Dollar impact is understandable without teaching the architecture.
- The repository already has AP procedures and a generic CSV path.
- It can produce value from thin exports while becoming stronger as evidence
  is added.
- Review outcomes can be labeled as confirmed, rejected, recovered, or
  unresolved, providing real validation data.
- A limited-scope recovery or internal-control review is easier to describe
  honestly than a whole-company audit opinion.

### Why AP is only the wedge

AppZen, Oversight, IDEA, and ERP controls already address AP. The workbench
must win on transparent deployment for messy exports, explicit coverage, low
false-positive review cost, portable workpapers, local/private operation, or a
price and implementation model suited to underserved teams. If pilots do not
confirm one of those advantages, AP should not become the long-term product.

### Target users, in priority order

1. **Boutique audit and recovery advisory firms.** They repeatedly receive
   inconsistent client exports and can reuse mappings and policy packs. They
   care about defensible workpapers and billable time. Objections: methodology
   ownership, liability, client-data security, and integration with existing
   workpapers.
2. **Small and mid-sized internal audit teams and controllers.** They need
   periodic AP reviews but may lack data specialists. Objections: ERP
   connectors, alert burden, IT approval, and proof that the tool finds more
   than existing controls.
3. **Public-sector payment integrity and inspector-general teams.** Public
   payments create transparency and recovery opportunities. Objections:
   procurement, accessibility, on-premises deployment, records retention, and
   agency-specific schemas.
4. **Audit methodology and software teams.** The procedure-contract and
   benchmark layer could become an SDK embedded in other products. This may be
   more defensible technically, but has a less direct initial buying motion.

Large external-audit firms and enterprises already committed to mature suites
are poor first targets.

### Commercial experiments

Do not set a final price before pilots. Test three buying models:

- fixed-fee AP diagnostic with an exportable evidence packet;
- recurring per-entity or per-engagement workbench subscription; and
- partner/SDK licensing for advisory firms that bring their own methodology.

A contingency share of confirmed recoveries may make the first sale easier,
but it can create independence, incentive, and revenue-recognition concerns for
audit firms. Use it only for clearly separated recovery services with legal and
professional review.

## UI: adjustable without becoming arbitrary

The UI should be a review workbench, not a chat window and not initially a
general drag-and-drop programming environment.

### Primary workflow

    Import -> Map -> Prove coverage -> Configure policy -> Run
           -> Review findings/refusals -> Request evidence -> Export packet

### Essential screens

| Screen | User outcome | Critical design requirement |
|---|---|---|
| Engagement setup | Define entity, period, fiscal year, currency, materiality, and intended procedures | Require approval for judgment-bearing settings |
| Data inventory and mapper | Upload files, profile fields, map source columns, reconcile row counts and control totals | Preserve originals; show transformations; never silently coerce |
| Coverage canvas | See each procedure against required data and independent evidence | Separate executable, partial, blocked, and not selected |
| Policy panel | Adjust thresholds, date windows, tolerances, canonicalization, and required evidence | Typed controls, safe ranges, rationale, version, approver |
| Run monitor | See procedure status, population, exclusions, warnings, and failures | A failed procedure cannot appear as zero exceptions |
| Review queue | Investigate CLASH, TENSION, ORPHAN, AMBIGUOUS, and ERROR separately | Put both sides of each seam and source rows side by side |
| Evidence requests | Generate missing-evidence requests grouped by owner and procedure | Show exactly which blocked tests each request unlocks |
| Validation lab | Compare policy versions on labeled cases and controls | Make review volume and false positives as visible as recall |
| Export/workpaper | Produce JSON/CSV and a human-readable review packet | Include lineage, policy snapshot, limitations, and sign-off |

### Role of AI

AI can assist with column mapping, document extraction, duplicate
explanations, request drafting, and narrative summaries. It should not silently
decide evidence sufficiency, materiality, or final disposition. Every proposed
mapping or policy change must be reviewable and deterministic after approval.
The core procedures should remain executable without an LLM.

### Recommended implementation shape

- Keep procedure logic as pure, tested Python functions.
- Add a procedure manifest and coverage compiler before building the UI.
- Use DuckDB or Polars for larger local populations and explicit typed schemas.
- Expose the engine through a FastAPI service.
- Build the durable UI in React/TypeScript with a component library suited to
  dense tables, split evidence views, and accessible review workflows.
- Store each engagement in a local or customer-controlled database/object
  store with encryption and configurable retention.
- Package a local deployment first; add managed cloud only after security and
  buyer requirements are understood.

Streamlit could validate layouts within days, but it should be treated as a
disposable prototype. It is weaker for complex review state, permissions,
sign-off, accessibility, and long-lived product architecture.

<!-- CONTINUE -->
