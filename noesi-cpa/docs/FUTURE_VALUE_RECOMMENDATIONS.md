# Future improvements and value recommendations

Date: 2026-07-15

This roadmap is grounded in the Python implementation currently in this
repository. It is not a claim that proposed features already exist.

## Executive recommendation

Build noesi as a **local-first accounting evidence and structural-coherence
workbench**, initially focused on accounts payable and linked ledger evidence.
Do not position it as generic anomaly detection or automated fraud proof.

The useful differentiator is the combination of:

1. full-population accounting tests;
2. an evidence-bearing document, entity, control, and value-flow graph;
3. cheap deterministic triage followed by narrowly routed KOMPOSOS analysis;
4. explicit separation of proved exceptions, structural anomalies, missing
   evidence, conjectures, and refusals; and
5. reproducible local receipts plus tamper-evident human dispositions.

The product earns value when it reduces the number of records an investigator
must review while preserving enough evidence to explain every escalation and
every conclusion the system refused to make.

## What works now

The current code provides:

- GL/TB CSV ingestion with column detection and procedure refusals;
- a local Audit Studio with browser upload for GL/TB CSV files;
- standard GL, journal-entry, Benford, AP, policy, and referential checks;
- a Rockwood accounting graph covering vendors, employees, purchase orders,
  vouchers, payments, controls, and optional normalized value flows;
- PO-to-voucher-to-payment chain triage;
- amount- and time-consistent directed round-trip review with legitimate-flow
  suppressions;
- vendor and GL-account relational-twin escalation through the in-repository
  KOMPOSOS Category implementation;
- source-row hashes, canonical finding receipts, explicit refusals, and a
  hash-chained disposition trail; and
- a development blind-injection benchmark with anomaly cases and legitimate
  look-alike controls.

The current development benchmark is regression evidence only. It is not
independent field accuracy because the detector and injected cases were built
inside the same project.

## Delivered since this roadmap (2026-07-15)

Two mechanisms from Priorities 5-6 now exist as load-bearing KOMPOSOS math, not
survey items. Both are on the same self-authored Rockwood data, so the numbers
below are **development evidence, not field accuracy** (Priority 7 still governs
any accuracy claim). The framing verdict from the survey stands: KOMPOSOS's real
contribution is *fast structural triage* — logic-speed batch decisions in place of
per-record reasoning — not the count of math modules wired in. Ricci, persistent
homology, and generic link prediction remain **deliberately unwired** as forcing.

- **Two-batch structural triage** (`noesis/audit/triage.py`, Priority 6 routing +
  Priority 5 accounting-path/required-diagram coherence). KOMPOSOS
  `Category.find_paths` (categorical composition) decides per disbursement whether
  the `PO -> voucher -> payment` composite **closes**; audit-owned coherence decides
  whether it **commutes**. The population splits into a sealed CLEARED batch and a
  sealed RESEARCH queue (`batch_receipt` seals the whole decision). Rockwood: 5241
  payments -> 5232 cleared, 9 researched (0.17%). One of the 9 is a *transitive*
  break (payment -> voucher -> missing PO) the single-hop referential check cannot
  see — a concrete case of composition catching what per-table checks miss.
- **Dempster-Shafer entity fusion** (`noesis/audit/fusion.py`, Priority 5 combine +
  the "Claims to avoid" guard against heuristic-stacking). KOMPOSOS
  `categorical.dempster_shafer` fuses per-entity detector evidence into a
  belief/plausibility interval **plus explicit conflict**; a benign
  `cleared_coherence` source (the entity's other clean disbursements) makes conflict
  real. It is **capped at STRUCTURAL_ANOMALY and can never emit a proved exception**,
  which is exactly the "multiple heuristics convert a conjecture into an exception"
  antipattern this document says to avoid. Rockwood: the 9 scattered orphans collapse
  into 4 vendor-level concerns ranked by belief (one vendor with 5 missing vouchers
  stands out at belief 1.00), each annotated with clean-history conflict context.

Both mechanisms are now scored by the blind-injection harness
(`noesis/audit/benchmark.py`) as ablations alongside the existing detectors. On the
injected Rockwood copy (4 planted anomalies + 4 legitimate look-alike controls):
triage recovers 2 conditions (missing-document ORPHAN, amount-conflict CLASH) with
**0 controls flagged**; fusion recovers 2 (the alias twins and the missing-document
vendor) with **0 controls flagged**; combined structural precision/recall/specificity
= 1.0. This is still **development evidence** — the injections and detectors live in
the same project — so it proves the new mechanisms do not regress recall or harm
specificity, NOT field accuracy. Independent validation (P7) remains the gate.

**Priority 7 machinery now exists** (`noesis/audit/validation.py`,
`docs/INDEPENDENT_VALIDATION.md`, `docs/independent_validation_manifest.template.json`).
It freezes+hashes the detector source, consumes an externally authored sealed label
manifest the detectors never import, runs every mechanism blind, and scores with
Wilson confidence intervals + per-mechanism ablations. It **enforces the gates**: a
run is `independent` only when the manifest author differs from the detector author
AND the case designer set `blind_ack`, with any supplied detector fingerprint
acknowledgement verified; `accuracy_claim_allowed` additionally requires the
minimum sample floor (>=10 anomalies, >=10 controls). This is not a formal power
analysis. Demonstrated refusing a same-author
Rockwood run (`NOT_INDEPENDENT_SAME_AUTHOR`). What is still needed is the *people/
process* part the harness cannot supply: an independent case designer and a new
engagement (different company/period/schema/currency), then replication across
engagements before any published claim.

**Update 2026-07-17 — Priorities 1–4 below are now DELIVERED and committed**, plus
the whole human-in-the-loop workflow layer that this roadmap did not anticipate:
- P1 multi-file engagement ingestion → `noesis/audit/engagement_ingest.py` (client
  vendor/PO/voucher/payment/bank/GL CSVs onto canonical roles with lineage/refusal);
- P2 procedure coverage compiler → `noesis/audit/procedures.py` (11 versioned
  contracts → executable/partial/blocked/not-selected coverage + evidence requests);
- P3 AP-to-GL and cash coherence → `noesis/audit/closure.py` (deterministic
  payment→bank→GL reconciliation; refuses what it cannot test);
- P4 investigator-ready evidence packet → `noesis/audit/evidence_packet.py` (sealed
  receipt v2 + human workpaper, parity with the UI);
- plus persistent risk/control/scope/completion workflow, evidence-request lifecycle,
  separation-of-duties, immutable runs, sealed workpaper lock (`workflow.py`,
  `procedure_execution.py`, `review.py`), and external field intake with serve-time
  hash verification and a `--draft` helper (`field_intake.py`, `engagement_view.py`).

The current roadmap and remaining work now live in
`docs/AUDIT_SYSTEM_VALUE_AND_ROADMAP.md`; the field pilot (P7's people/process half)
is the active milestone. The Priority sections below are retained as the original
2026-07-15 design rationale — read P1–P4 as "as-built rationale", not open work.

## Largest current gaps

1. ~~Browser upload accepts individual GL/TB CSVs, not a complete linked client
   engagement.~~ **Resolved 2026-07-17:** `engagement_ingest.py` + the engagement UI
   open a complete linked client engagement (vendor/PO/invoice/payment/bank/GL) with
   per-file hashes, control totals and lineage. (The studio GL upload remains a
   separate single-file specialist path.)
2. Rockwood has no payment-to-GL key or inbound counterparty flow, so the code
   correctly refuses those conclusions.
3. Structural twins use deliberately conservative exact candidate bucketing;
   near-twins and calibrated similarity are not yet production-ready.
4. Receipts preserve useful evidence but do not prove source authenticity,
   extraction completeness, authorship, or time of existence.
5. The benchmark is small, synthetic by injection, and not independently
   designed or labeled.
6. Review-volume reduction is currently a proxy, not measured investigator
   labor savings.

## Priority roadmap

> **Status 2026-07-17:** Priorities 1–4 are DELIVERED (see the "Delivered since"
> section above); P5 (structural escalation) and P6 (routing/performance) partly
> landed as triage/fusion; P7's harness exists but its independent-pilot half is the
> active milestone. The sections below are the original design rationale.

### Priority 1: multi-file engagement ingestion

This is the most important next build because structural accounting questions
need linked evidence, not isolated ledgers.

Add a local engagement workspace that accepts multiple CSV files and lets the
user identify or map:

- vendor/customer/employee masters;
- purchase orders and approval events;
- invoices or vouchers;
- payments and receipts;
- journal entries and lines;
- bank or cash-disbursement records;
- shipments or goods receipts; and
- entity, intercompany, period, currency, and policy data.

Each uploaded file should be immutable within the engagement and receive a
SHA-256 digest. Preserve original row numbers, raw values, normalized values,
mapping decisions, rejected rows, and control totals.

Value added: this turns the Rockwood-only structural work into something a
client can use on its own exports.

### Priority 2: procedure coverage compiler

Define a machine-readable contract for every audit procedure:

- required tables, columns, keys, types, periods, and units;
- required independent evidence;
- expected relationship cardinality;
- policy parameters and tolerances;
- executable, partially executable, blocked, and refused states; and
- the exact meaning of each possible finding class.

Compile uploaded engagement data against those contracts before running the
detectors. Generate a coverage matrix and an evidence-request list.

Value added: users immediately learn what was tested, what population was
covered, and what additional evidence would unlock blocked procedures.

### Priority 3: complete AP-to-GL and cash coherence

Extend the evidential graph across:

    PO -> receipt -> invoice/voucher -> payment -> bank -> GL

Then answer concrete questions:

- Does every payment have the required upstream authorization and evidence?
- Do document amounts, currencies, entities, and dates reconcile along every
  required path?
- Does the payment appear in the bank evidence and the correct GL period?
- Do the subledger and GL views agree on their overlap?
- Are reversals, corrections, and intercompany settlements documented?

Use deterministic reconciliation for proved differences. Use categorical path
comparison only for alternative-path structure and keep heuristic results as
structural anomalies.

Value added: this is a defensible way to find broken chains and incompatible
paths that single-table checks cannot see.

### Priority 4: investigator-ready evidence packets

Create receipt version 2 with:

- engagement, run, procedure, policy, and software versions;
- source file digest, original row locator, and normalized record ID;
- schema mapping and transformation history;
- graph neighborhood and compared paths;
- values, units, dates, tolerances, and intermediate calculations;
- coverage denominator and excluded/refused records;
- finding class, limits, and requested follow-up evidence; and
- preparer, reviewer, disposition, note, and timestamps.

Keep the JSON receipt portable and add a human-readable workpaper export.
Digital signing and independent timestamping can be optional later controls;
do not imply that a plain content hash authenticates the source.

Value added: faster review, easier reperformance, and a defensible handoff to
another auditor or client.

### Priority 5: better structural escalation

Improve one audit question at a time rather than enabling every generic oracle
strategy.

Recommended mechanisms:

| Mechanism | Audit question | Required safeguard |
|---|---|---|
| Relational fingerprints | Are two vendors, accounts, employees, or entities suspiciously interchangeable in observed roles? | Use master-data attributes and legitimate shared-service controls; never infer common ownership as fact. |
| Accounting path coherence | Do alternative document/subledger/GL paths produce compatible amount, date, entity, and currency outcomes? | Accounting-owned semantics and deterministic comparison before mathematical scoring. |
| Required-diagram or horn checks | Which policy-required document or approval relationship is absent? | A versioned accounting schema must require the edge; output expected-but-missing, not invented fact. |
| Directed flow topology | Does value return through an unusual, persistent, amount-consistent route? | Verify economic direction, time, amount, entity, reversals, and intercompany purpose. |
| Geometry/bridge ranking | Which intermediaries or accounts form unusual funnels or bottlenecks? | Treat only as prioritization until validated against labeled cases. |
| Logical verification | Do explicit policy constraints hold independently of a similarity score? | Formalize the accounting rule and evidence inputs before claiming proof. |

Do not enable generic link prediction, persistent homology, Gray coherence,
Kan extensions, horns, Ricci geometry, HoTT, cubical, operadic, activity, or
cellular mechanisms merely because they exist. Each mechanism needs a useful
audit question, an input contract, negative controls, cost limits, and an
honest output class.

### Priority 6: calibrated routing and performance

Retain the cheap-to-expensive design:

1. profile and reconcile the full population;
2. run deterministic rules;
3. assign transparent escalation energy;
4. extract bounded suspicious neighborhoods;
5. invoke KOMPOSOS only on those neighborhoods; and
6. record why each neighborhood was or was not escalated.

Measure runtime, memory, records escalated, candidate-pair growth, and review
queue size. Add hard caps and refusal receipts when a mechanism exceeds a safe
budget. For large engagements, evaluate a local columnar execution layer only
after profiling identifies actual bottlenecks.

Value added: predictable local operation and a review queue small enough to be
economically useful.

### Priority 7: independent validation

The next accuracy claim must come from evidence independent of detector
development.

Recommended protocol:

1. Freeze and hash a detector version before receiving the hidden manifest.
2. Have a different person or organization design cases and legitimate
   controls, or label real resolved investigations.
3. Preserve pristine findings separately from injected conditions.
4. Test multiple entities, periods, schemas, currencies, and data-quality
   levels.
5. Compare existing checks, structural checks, combined checks, and mechanism
   ablations.
6. Measure precision, recall, specificity, false positives by pattern,
   runtime, escalated population, confirmed dollars, and investigator minutes.
7. Publish confidence intervals and every material benchmark limitation.

The development injection generator should remain useful for regression tests,
but its results must continue to be labeled development evidence rather than
field accuracy.

## Product and commercial value

### Best initial use case

Start with an **AP evidence coverage and structural recovery review** for small
and mid-sized internal-audit teams, controllers, public payment-integrity
groups, and boutique advisory firms.

The deliverable should be:

- a data and procedure coverage map;
- a small ranked investigation queue;
- proved accounting exceptions separated from structural review items;
- missing-evidence requests;
- source-linked evidence packets; and
- quantified time, review-volume, and confirmed-dollar outcomes.

AP is the entry point because money impact is understandable and the current
code already has relevant tables and checks. Duplicate-payment detection alone
is not a moat. The long-term value is cross-document structural coherence,
honest refusal, and portable evidence.

### Metrics that demonstrate customer value

Track these during pilots:

- percentage of intended population successfully reconciled;
- percentage of procedures executable at first upload;
- missing-evidence requests and time to resolution;
- records escalated as a percentage of population;
- investigator minutes per confirmed issue;
- false positives by structural pattern;
- confirmed prevented or recovered dollars;
- time from upload to review-ready packet; and
- percentage of findings independently reperformable from the receipt.

Do not substitute detector recall on injected cases for customer value.

## Security and operational improvements

Before production use, add:

- engagement isolation and configurable local retention/deletion;
- encryption at rest and protected keys;
- authentication, roles, and preparer/reviewer separation;
- signed release and dependency provenance;
- audit logs for imports, mappings, policy changes, exports, and dispositions;
- backup and recovery tests;
- safe limits for file size, row count, and graph expansion;
- formula-injection-safe CSV/Excel exports; and
- documented threat modeling for malicious or malformed client files.

Local-first is valuable only if local storage is controlled and understandable.

## Claims to avoid

Until independently established, do not claim:

- real-world accuracy from Apollo or the in-project Rockwood injections;
- that a graph cycle proves fraud;
- that structural twins prove common ownership or duplicate identity;
- that multiple heuristics convert a conjecture into an exception;
- that a receipt hash proves source authenticity or completeness;
- that generic KOMPOSOS link prediction is an accounting anomaly detector; or
- that full-population processing means every relevant audit procedure ran.

## Recommended next three releases

### Release 1: local engagement bundle

- Multi-file upload and schema mapping.
- Source hashes, row lineage, control totals, and coverage matrix.
- Existing deterministic checks and explicit refusals over uploaded data.

### Release 2: AP-to-GL structural coherence

- Linked AP, bank, and GL graph.
- Required-chain, overlap reconciliation, round-trip, and relational-twin
  review.
- Energy-routing report and evidence packet version 2.

### Release 3: independently evaluated pilot

- Frozen detector build.
- Independent hidden cases or adjudicated real findings.
- Ablation, review-time, false-positive, and confirmed-dollar report.
- Product decisions based on measured user value rather than feature count.

## Decision rule

Continue investing in a mathematical mechanism only when it does at least one
of the following on independent data:

- finds a material condition ordinary checks miss;
- materially reduces investigator review time at equal recall;
- turns an ambiguous finding into a reproducible evidence request;
- improves cross-source coverage or reconciliation; or
- produces a clearer, more defensible workpaper.

Otherwise exclude it. The moat should be useful accounting conclusions and
review savings, not the number of mathematical modules connected.
