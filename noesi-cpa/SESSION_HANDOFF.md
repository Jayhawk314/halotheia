# noesi — session handoff (read this first on a fresh session)

*Updated 2026-07-17. Self-contained: what noesi is, the current plan, and what to
do next. Canonical manual: `docs/MANUAL.md`. Current roadmap:
`docs/AUDIT_SYSTEM_VALUE_AND_ROADMAP.md`. Live companion: `ARCHITECTURE_MAP.md`
(load-bearing vs relic / trim guide). Archived 2026-07-13 planning docs and the
pre-audit handoff changelogs now live in `docs/archive/`.*

## Session summary — 2026-07-16/17 (survey → durability → pilot readiness)

This session surveyed the whole repo with fresh eyes, then closed the three gaps
that mattered most before the field pilot:

1. **Committed the flagship.** The entire human-in-the-loop workflow layer
   (~4,800 lines: `workflow.py`, `procedures.py`, `procedure_execution.py`,
   `review.py`, `field_intake.py`, UI, docs, tests) existed only as uncommitted
   working-tree files — the single biggest risk in the repo. Now durable:
   `e520a32`. The worktree is clean; keep it committed going forward.
2. **Closed the intake→UI seam** (`3d8a8f0`). Field-intake validation used to be
   advisory — the UI could serve raw CSVs it never verified. Now
   `engagement_view --serve --manifest <json>` re-validates at serve time,
   serves ONLY hash-verified files, refuses on any mismatch, and carries the
   intake receipt (authorship, verified hashes, lineage) into the workflow
   snapshot, a review-panel provenance row, and the sealed evidence packet.
3. **Cut pilot friction** (`8cdad53`). `field_intake --draft <folder>` drafts a
   manifest from a folder of CSV exports, computing only what bytes can prove
   (SHA-256, rows, headers, canonical-role guess). It never fabricates
   independence: authorship stays blank, `external_to_noesi` starts false, and
   `control_total` stays null (take it from the source system — summing the CSV
   would be circular). A raw draft is refused by the validator; a completed one
   validates cleanly.
4. **Consolidated the docs** (`1f44dd5`). README corrected (test count, field
   quick start, workflow-layer engine rows), the dead vendor-KOMPOSOS sections
   removed from this file, HANDOFF/CLAUDE_HANDOFF banner-marked historical,
   `docs/MANUAL.md` declared canonical.

Verified at close: **206 tests passed** (~133s), trail chain intact, live UI on
8790 healthy with unchanged Rockwood state. Known items deliberately deferred:
identity is self-asserted strings (documented; OS-user capture is a cheap
post-pilot strengthener), `engagement_view.py` is a 1,600-line single file worth
splitting before pilot churn, `pyproject.toml`'s description still describes the
old cognition-loop era, and the legacy `plugins/`/`aero/` stack (~5k lines) is
untouched dead weight pending a deliberate trim decision.

## 2026-07-16 checkpoint (supersedes stale NEXT labels below)

- The operable engagement UI now accepts Rockwood, Apollo, or client role CSVs and has
  persistent Planning, Risk, Controls, Substantive, Scope and Completion decisions.
- Manual risks/controls, control-reliance gates, completion workpaper references and
  browser-computed SHA-256 evidence metadata are built.
- `noesis/audit/procedures.py` now provides versioned procedure contracts, compiled
  executable/partial/blocked/not-selected coverage, grouped evidence requests, procedure
  selection rationale and risk-to-procedure linkage. These gates flow into the workpaper.
- Evidence requests now persist through request/receipt/validation/rejection/supersession;
  original files are stored locally with server-verified hashes and sealed lineage.
  Validated support changes coverage only after approval by a different reviewer, and a
  newly supported procedure is `ready_to_run`, never silently completed.
- Approved evidence now executes registered incremental bank, GL, goods-receipt,
  AP-control-balance, split-payment and value-flow procedures after server-side hash and
  field verification. Runs preserve versions, input mappings/hashes, population,
  exceptions and sealed receipts; run review is a Completion gate.
- Engagement team assignment, per-source extraction/transformation approval, immutable
  rerun history, explicit supersession and sealed workpaper lock/unlock are operating.
  `field_intake.py` validates externally authored manifests and exact source hashes.
- Full suite: **206 passed** on 2026-07-16. The workflow layer is now COMMITTED
  (`e520a32` workflow layer, `3d8a8f0` manifest-serving, `1f44dd5` docs,
  `8cdad53` draft helper) — the worktree is clean; keep it that way.
- `engagement_view --serve --manifest <json>` now serves a field engagement ONLY
  through the validated manifest: hashes re-verified at serve time, refuses on any
  mismatch, intake receipt carried into the workflow view and evidence packet.
- `field_intake --draft <folder>` drafts the manifest mechanically (hashes, rows,
  role guesses); authorship/extraction claims stay blank and a raw draft is
  refused, so drafting can never manufacture independence.
- Next milestone: run an independently authored field pilot with external auditor review;
  use its observed failures and review notes to choose the next engineering phase.
  Do not prioritize another KOMPOSOS math family before those milestones.

## Runtime
- Workspace: `C:\Users\JAMES\github\noesi` (branch `materiality-ranking`; the
  workflow layer is committed as of 2026-07-16 — keep commits current).
- Python interpreter: `C:\Users\JAMES\github\noesi\.venv\Scripts\python.exe`.
  Run tests with it: `-m pytest -q`.
- Live UI command: `.\.venv\Scripts\python.exe -u -m noesis.audit.engagement_view
  --serve --no-open --port 8790`; verified at `http://127.0.0.1:8790/`.
- Live Rockwood snapshot at handoff: 11 procedure contracts, 6 evidence requests,
  17 review-source records, no incremental runs yet, workpaper unlocked.

## Next-agent operational handoff

The next milestone is an independently authored field engagement, not another demo or
math family. Obtain real external CSV exports plus a completed
`docs/field_engagement_manifest.template.json`, validate them with
`python -m noesis.audit.field_intake`, then open the engagement with
`python -m noesis.audit.engagement_view --serve --manifest <manifest.json>` — the UI
serves only the hash-verified files and refuses on any mismatch. Record what fails
during external auditor review. Do not manufacture "independent" evidence inside this
repository.

Load-bearing implementation added in this development sequence:

- `procedures.py`: 11 versioned contracts, coverage compiler, evidence requests,
  selection overlay, approved-evidence overlay and run-result overlay.
- `workflow.py`: persistent stage/risk/control/scope/completion state; evidence lifecycle;
  team assignment; data approvals; separate run reviews; rerun requests; readiness gates;
  workpaper lock/unlock and lock history.
- `procedure_execution.py`: server-side stored-hash verification, canonical parsing and
  incremental executors for Bank, GL, Goods_receipts, AP_control_balance, split-threshold
  policy and Value_flows; sealed findings and superseding run IDs.
- `review.py`: source review register, immutable-run review overlay and canonical lock
  snapshot hash.
- `field_intake.py`: external-authorship/manifest/hash/role/extraction validator using the
  production ingestion path.
- `engagement_view.py`: all workflow APIs and UI controls, local evidence store, execution,
  exception disposition, reruns, source approvals and lock enforcement.
- `evidence_packet.py`: exports the same procedures, requests, run/history/review state,
  source approvals, lock state, findings, dispositions and readiness shown by the UI.

State is under `state/`: `engagement_workflow.json`, `dispositions.json`, `trail.jsonl`
and the content-addressed `evidence/` store. Preserve these unless the user explicitly
asks to reset an engagement. A locked workpaper rejects workflow updates, UI evidence
uploads and UI finding dispositions; unlock requires an assigned reviewer/partner and
creates a superseding lock record.

Verification at this checkpoint: **206 tests passed**, browser JavaScript passed
`node --check`, `git diff --check` passed, and the live API/page were verified after the
server restart. Use the approved full command `.\.venv\Scripts\python.exe -m pytest -q`;
Windows sandbox temp-directory failures are infrastructure errors, so run this command
with the already-approved elevated test permission when necessary.

Known boundaries to preserve in communication and engineering:

- The independent field pilot has not happened because no external evidence/reviewer was
  supplied. The validator and workflow are ready for it.
- The current Rockwood review register derives metadata fingerprints for bundled ACL
  tables; client/field CSVs carry real file SHA-256 values.
- Content hashes and the decision chain are tamper-evident, not authenticated signatures
  or trusted timestamps.
- Incremental executors cover six evidence-unlocked procedures; the original five
  executable Rockwood procedures still run through the main unified audit path.
- The application preserves immutable run history and lock history. Direct manual editing
  of local state files is outside the application control boundary and is detectable only
  to the extent covered by trail/packet hashes.
- Do not prioritize additional KOMPOSOS mathematics until field evidence exposes a
  procedure or review problem that a specific mathematical tool would solve.

## What noesi is now (an operable, honest audit tool)
Ingest real books → run checks → emit canonical `SeamVerdict` receipts (SHA-256
sealed) with first-class **refusal** ("cannot check X") and a strict wall between
**exceptions** and **advisory** signals. Operable three ways:
- **Ledger** (`python -m noesis.audit.ledger`) → static shareable HTML.
- **Studio** (`python -m noesis.audit.studio`) → local control panel; levers
  (materiality / overbill-tol / dup-window / Benford-band) **re-run the engine**;
  **disposition + Summary of Audit Differences**; **CSV upload** (`/api/upload`)
  to audit a client file; every disposition logged to a **tamper-evident
  hash-chained trail** (`noesis/audit/trail.py`).
- **MCP** (`python -m noesis.mcp.server`, needs `pip install -e .[mcp]`) → 9 tools
  so an AI agent drives the whole plan→execute→review→dispose→conclude loop.

Engines built: `gl.py` (ingest ANY client GL/TB CSV — column detection +
coverage/refusal), `rockwood.py` (whole-company ACL: referential integrity + AP
recovery), `policy.py` (Cypress/Metaphor policy seams), `ap/` (duplicate/split/
overbill), `audit/` (Apollo recompute benchmark), `fs/` (Beneish/Altman on live
SEC EDGAR), plus the ACL `.FIL`/`.layout` reader (`acl.py`).

## Historical build plan: the graph-coherence engine (already implemented)
The plain checks above are **table stakes** (ACL/IDEA/MindBridge do them). The
distinguishable value is **full-population STRUCTURAL coherence** — fraud
patterns per-record analytics can't see, made affordable by triage:
- **Yoneda relational fingerprint** → duplicate/shell vendors, related parties,
  account twins (nodes with identical relational structure).
- **Persistent homology (Betti-1 loops)** → round-tripping / circular payments /
  lapping.
- **Ollivier–Ricci curvature** → conduit/funnel entities.
- **Composition / transitive closure** → broken PO→voucher→payment→GL chains.
Fuse with **Dempster–Shafer** + **sheaf coherence**; classify **AGREE / ORPHAN /
HOLLOW / REJECT** (noesi's seam verdict = KOMPOSOS's dual-engine delta). Emit each
as a `SeamVerdict` so it flows into ledger/studio/MCP/SAD.

**Already started** (in the working tree): `gl.ingest_file` and
`rockwood.coverage_report` now return a `structural_coherence` block with a
`routing` map; the first structural detector — **account relational twins via a
Yoneda fingerprint on a local KOMPOSOS `Category`** — emits
`gl.structural_coherence_v1` verdicts (`finding_class=STRUCTURAL_ANOMALY`,
`mechanism=audit_yoneda_fingerprint_on_komposos_category`, content-hashed
`source_rows`). See `tests/test_gl.py::test_uploaded_gl_routes_account_twins_through_local_komposos`.

## What KOMPOSOS actually buys us — settled 2026-07-15 (read this)
We surveyed ALL the vendored KOMPOSOS math against one bar: does it give noesi a
capability others can't, without *forcing* a mechanism in? Verdict:
- **The real value is FAST STRUCTURAL TRIAGE.** KOMPOSOS's edge in other domains
  is using categorical *composition* logic to batch a whole population into
  "coheres, leave it" vs "doesn't, research it" — logic-speed decisions where an
  LLM would reason case-by-case. That is the moat for audit too.
- **Built: the two-batch triage pass** (`noesis/audit/triage.py`). KOMPOSOS
  `core.category.Category.find_paths` (categorical composition) decides, per
  disbursement composition `PO→voucher→payment`, whether the composite **closes**;
  audit-owned coherence decides whether it **commutes** (amounts/dates). Output =
  two SEALED batches: **CLEARED** (one AGREE batch receipt + `cleared_seal`) and a
  **RESEARCH** queue (`ORPHAN`/expected-but-missing, `CLASH`/incoherent), plus a
  `batch_receipt` sealing the whole decision. Wired into `run_structural_audit`
  (`["triage"]`) and `coverage_report` (`structural_coherence.triage`). First-class
  refusal if KOMPOSOS is unavailable. Tests: `tests/test_triage.py` (4).
- **Real proof (Rockwood):** 5241 payments → **5232 cleared, 9 researched (0.17%)**.
  Concrete differentiation: 8 of the 9 = the single-hop `Payments→Vouchers` FK
  break (8), but the **9th is a *transitive* break** (payment→voucher→**missing
  PO**) that the single-hop check cannot see — composition catches a chain break
  per-table checks miss. That is the honest value story; don't oversell beyond it.
- **Built: Dempster–Shafer entity fusion** (`noesis/audit/fusion.py`). KOMPOSOS
  `categorical.dempster_shafer` (`MassFunction`/`combine`/`discount`) fuses per-entity
  evidence from independent detectors into a **belief/plausibility interval + explicit
  conflict**. Concern sources (twins, triage ORPHAN/CLASH, round-trip) put mass on
  `{CONCERN}`; a benign source (`cleared_coherence`: the entity's *other* disbursements
  compose cleanly) puts mass on `{BENIGN}` so **conflict is real**. Decision rule
  (honest, capped): belief≥0.5 → STRUCTURAL_ANOMALY/TENSION (high conflict *annotates*,
  never buries it); belief<0.5 & conflict≥0.10 → AMBIGUOUS/CONJECTURE; else weak
  CONJECTURE. **Never a proved exception.** Only entities with ≥2 distinct detectors
  fuse. Wired into `run_structural_audit["fusion"]` + `coverage_report`. Tests:
  `tests/test_fusion.py` (5). **Real proof (Rockwood):** the 9 scattered orphan findings
  collapse into **4 vendor-level concerns ranked by belief** — `VN-0010390476508` with
  5 missing vouchers stands out at belief 1.00 vs three single-orphan vendors at ~0.7,
  each annotated with clean-history conflict. That per-entity ranking + conflict context
  is the value (clearer workpaper); don't oversell past it. NOTE twins=0 findings on
  Rockwood (no pair ≥0.9 similarity), so fusion currently runs on triage signals.
- **Phase 3: composition triage scaled** (`noesis/komposos_bridge.py`, `noesis/audit/triage.py`,
  `tests/test_triage.py`). Profiling showed the per-payment `find_paths` BFS was 67% of
  triage runtime (quadratic). Replaced with `CategoryGraph.reachable_from(sources, max_length)`
  — one multi-source BFS from the PO nodes over a once-built adjacency index (O(V+E)),
  then O(1) per-payment closure lookup; composition semantics identical. Added
  `load_category_graph(..., persistent=False)` so the stateless audit pass skips SQLite
  write-through (kills the datetime-adapter warning flood). Results unchanged (Rockwood
  5232/9, same batch_receipt). Measured: Rockwood triage **3.24s → 0.19s** (~17×); linear
  **~0.030 ms/payment** flat 5k→80k (80k payments in 2.56s); full suite **262s → 136s**,
  warnings **633k → 218**. Scale-guard test at 10k payments (<8s). NOTE: the twin detector
  still uses persistent+native_paths per candidate, but bounded by the escalation cap, so
  not a population-scale surface. That completes Phases 1-3 of the full-audit build.
- **Hardening pass (code review, 2026-07-15)** — high-effort review of the new modules (no git
  → reviewed working tree). Fixed: (1) closure recorded source-row `0` for matched bank/GL rows
  instead of the real CSV row (evidence-lineage corruption) — now tracks real indices;
  (2) evidence packet embedded the full 5,232-item cleared-batch composition list (672KB JSON)
  — now capped to a 25-sample + count (`_cap_value`), 295KB, full set still seal-verifiable.
  Noted-not-fixed: duplicate bank rows for one payment collapse (double bank disbursement masked
  — enhancement, not regression); GL amount match is single-line (split postings could false-CLASH
  — documented v1 limit); minor dead check in `unified._class_of`. Security posture per READINESS
  confirmed local-first (127.0.0.1 servers, HTML escaped, no formula-injection export surface).
  Suite still 166 passed.
- **Bank/GL closure built** (`noesis/audit/closure.py`, `tests/test_closure.py`) — Codex
  Priority 3. Extends the composite past payment to bank + GL with DETERMINISTIC reconciliation
  (not heuristics): `bank_gl_closure(tables)` checks each payment is cleared through the bank
  (presence + amount), posted to GL in the correct period (cutoff + amount-line match), and flags
  bank disbursements with no recorded payment. Emits EXPECTED_BUT_MISSING (evidence gaps, ORPHAN)
  or PROVED_EXCEPTION (CLASH). Active only when Bank/GL tables present; refuses bank_clearing /
  gl_posting when absent, and ALWAYS refuses subledger_gl_balance_tie (needs AP-control balances,
  not faked). Wired into `run_structural_audit` (`["closure"]` stats, replaces the hardcoded
  payment_to_gl refusal). Bank+GL added to engagement_ingest ROLE_SCHEMAS (client can supply
  them, renamed columns mapped). unified `_cycle_of` maps `closure.*` → cash (bank) /
  financial_statements (GL). Verified: synthetic engagement catches uncleared payment, wrong-period
  GL posting, unrecorded bank outflow; Rockwood refuses all three (no bank/GL).
- **Evidence packet export built** (`noesis/audit/evidence_packet.py`,
  `tests/test_evidence_packet.py`) — Codex Priority 4, "receipt v2". `build_engagement_packet(
  report, *, dispo_path, trail_path, materiality, engagement_files)` bundles per finding: the
  full sealed receipt, classification (cycle/assertion/phase/class), source-row lineage,
  figures/parameters/tolerances, limits, and the disposition WITH its hash-chained trail
  entries (via new `trail.read_chain`); plus engagement coverage, refusals, trail verify+head,
  disposition summary, optional SAD, and a `packet_seal` (content_hash of the whole packet —
  self-verifying). `render_workpaper(packet, embedded=)` = a self-contained human-readable HTML
  workpaper (reuses `_STYLE`). CLI: `python -m noesis.audit.evidence_packet [--apollo|--acl]
  --materiality N --out packet.json --workpaper wp.html`. HONEST disclaimer travels in the
  packet: a content hash is tamper-evident, it does NOT authenticate the source / prove
  completeness / prove authorship-or-time (signing + timestamping are future controls).
  Published Rockwood workpaper (38 findings): https://claude.ai/code/artifact/4fd77e82-5f7b-4cc3-a4d9-a02988ad39e2
- **SAD wired into the engagement view** (`engagement_view.py`, `tests/test_engagement_view.py`).
  Operable view has an "Overall materiality" input + a live Summary of Audit Differences panel:
  disposition a dollar exception (CLASH/ORPHAN) `unadjusted` and it accumulates against
  materiality to an immaterial/material conclusion, updating on every disposition and
  materiality change. Reuses `disposition.summary_of_differences` verbatim (no reimpl) via a
  `GET /api/sad?materiality=X` endpoint; helper `sad(report, materiality, dispo_path)` +
  `_sad_rows`. Real Rockwood: 33 candidate misstatements. Tests: HTTP SAD round-trip +
  conclusion flips at the materiality threshold.
- **Engagement view is now OPERABLE** (`noesis/audit/engagement_view.py`,
  `tests/test_engagement_view.py`). `python -m noesis.audit.engagement_view --serve
  [--apollo]` serves the process view on 127.0.0.1 with a disposition control (STATUSES)
  + note on every finding. Each disposition is persisted (`disposition.py`, keyed
  `engagement|domain|key`) AND sealed into the tamper-evident hash-chained trail
  (`trail.py`, actor `engagement_view`) — the SAME store the studio writes, so decisions
  are consistent. Header shows a live trail badge (N decisions · chain intact/BROKEN).
  Testable helpers `dispose()` / `engagement_state()` + `make_handler()` (HTTP layer
  unit-tested via a real ThreadingHTTPServer round-trip). Static (read-only) render is
  unchanged and still the published artifact; operability is local-first by design
  (dispose/state endpoints are 127.0.0.1 only, so NOT published as a static artifact).
- **Phase 2: engagement view UI built** (`noesis/audit/engagement_view.py`,
  `tests/test_engagement_view.py`). Renders a `UnifiedReport` as the traditional
  audit-process file — sections for risk assessment / controls / substantive (by cycle)
  / completion + a first-class scope/refusal panel — reusing the ledger's `_STYLE`
  (brass/ink, both themes) with pure-HTML `<details>` rows (no JS, self-contained,
  CSP-safe). `render_engagement(report_dict, embedded=)`, `build_engagement_view(apollo=|acl=)`,
  CLI writes `state/engagement_view[_apollo].html`. Large evidence arrays capped
  (`_ev_val`) so the sealed cleared-batch can't bloat the page. Published demo (Apollo,
  8 cycles): https://claude.ai/code/artifact/a3658da9-77de-42c7-8baa-a5479bf986a8
  (redeploy: republish the same scratchpad file path). NEXT: Phase 3 = scale (bound
  triage BFS / cache the KOMPOSOS category).
- **Unified engagement spine built** (`noesis/audit/unified.py`, `tests/test_unified.py`).
  Connects the three siloed engines — nine-cycle recompute/risk (`run.py`), AP structural
  (`structural`/`triage`/`fusion`), FS (`fs/`) — into ONE process-shaped report. Adds no
  detection: `classify_verdict` tags each sealed `SeamVerdict` with cycle × assertion ×
  phase × class (rules keyed off domain/policy/evidence; tags are an OVERLAY keyed by
  `receipt_id`, never mutated into evidence, so seals are preserved). `AUDIT_PHASES` =
  risk_assessment→controls→substantive→completion→scope. Adapters `unified_ap_audit(tables)`
  (Rockwood/client AP) and `unified_cycle_audit(engagement)` (Apollo 9 cycles) both feed
  the same `UnifiedReport` (process_view / coverage / summary / to_dict for the ledger).
  CLI: `python -m noesis.audit.unified [--apollo]`. Demo: Rockwood → 38 verdicts in
  SUBSTANTIVE/payables + SCOPE refusals; Apollo → 28 verdicts across 8 cycles in
  RISK_ASSESSMENT + SUBSTANTIVE. This is Phase 1 (data) of the full-audit connection.
  NEXT: Phase 2 = extend the ledger UI into the unified engagement view over
  `UnifiedReport.to_dict()`; Phase 3 = scale (bound triage BFS / cache category). A single
  engagement carrying BOTH AP tables and subledgers can be merged by concatenating verdict
  lists into `unify()` — the mechanism is there; our two datasets are just separate.
- **Multi-file client engagement ingestion built** (`noesis/audit/engagement_ingest.py`,
  `tests/test_engagement_ingest.py`). Maps a client's OWN separate CSVs (vendor master,
  POs, invoices/vouchers, payments, optional employees/value-flows) — with arbitrary
  column names — onto the canonical AP roles the engine already consumes, so
  referential/AP-recovery/triage/fusion run on real client books, not only the Rockwood
  ACL. Per-file SHA-256 + control totals + row lineage (source_row/source_hash),
  unmapped columns and absent required keys recorded as refusals (never guessed).
  `engagement_coverage_report()` runs the whole engine + refuses absent procedures
  (e.g. payment_to_gl_coherence when no GL file). CLI:
  `python -m noesis.audit.engagement_ingest --company X --vendors v.csv
  --purchase-orders po.csv --vouchers inv.csv --payments pay.csv`. This is Priority 1
  (the #1 "make it real" blocker) — lets a client point noesi at their exports. NOTE
  perf: triage's `find_paths` is per-payment BFS over all morphisms; fine at Rockwood
  scale (~5k), needs bounding before 100k+ (the next hardening item).
- **Priority 7 independent-validation harness built** (`noesis/audit/validation.py`,
  `docs/INDEPENDENT_VALIDATION.md`, template manifest). Freezes+hashes detector source
  (`detector_fingerprint`), consumes an **externally authored sealed manifest** the
  detectors never import, runs blind, scores with **Wilson CIs** + per-mechanism
  ablations. Gates: `independent` iff manifest.author≠detector-author AND `blind_ack`;
  `accuracy_claim_allowed` also needs ≥10 anomalies/≥10 controls. Demonstrated
  **refusing a same-author Rockwood run** (`NOT_INDEPENDENT_SAME_AUTHOR`, claim
  disallowed). Tests: `tests/test_validation.py` (9). Hardened later: 19-source
  fail-closed fingerprint, strict manifest sealing, fingerprint-mismatch gate, token
  co-occurrence scoring, Wilson CIs on precision/recall/specificity; audited in
  `docs/INDEPENDENT_TECHNICAL_AUDIT_2026-07-15.md`. What's left is the people/process
  part the harness can't supply: an independent case designer + a NEW engagement, then
  replication across engagements. This is the real accuracy gate — everything on
  Rockwood remains development evidence.
- **Blind injection now scores triage + fusion** (`noesis/audit/benchmark.py`
  ablations). On the injected Rockwood copy (4 anomalies + 4 legit look-alike
  controls): triage recovers I-MISSING + I-AMOUNT (FP=0), fusion recovers I-ALIAS +
  I-MISSING (FP=0); combined P/R/S = 1.0. Still **development evidence** (injections +
  detectors same project) — proves no regression/specificity harm, NOT field
  accuracy. Independent validation (P7) is still the real gate.
- **KOMPOSOS math verdicts:** Yoneda ≈ weighted Jaccard on our graph → keep as
  honest provenance for twins, NOT a unique signal. **Ricci + persistent homology:
  DEFERRED as forcing** — Ricci ran but barely separated a planted conduit from
  ordinary nodes; the directed amount/time cycle DFS is already more specific than
  Betti-1. Don't wire them until a labeled case demands it. Protein geometry, the
  self-improvement loop, and generic link-prediction strategies: out of scope.

## KOMPOSOS status (historical decisions, settled)
`KOMPOSOS-V-base` is already vendored at the repo root and wired in via
`noesis/komposos_bridge.py`. Only the STRUCTURAL math transfers to audit
(composition/`Category`, Yoneda fingerprint, Dempster–Shafer fusion); the oracle's
link-prediction strategies are the wrong objective and stay unused. Ricci and
persistent homology were evaluated and DEFERRED as forcing (see the settled
2026-07-15 verdicts above). Do not add another math family unless a field-observed
audit problem specifically requires it.

## Honesty rules to keep (the product IS the honesty)
- Don't present a self-authored benchmark as a real accuracy number (Apollo 17/17
  is circular). The blind-injection is the honest measure.
- Only the STRUCTURAL subset of KOMPOSOS transfers to audit; don't wire in the
  link-prediction machinery — it produces confident guesses, not audit findings.
- Local-first: client data never leaves the machine (studio 127.0.0.1, MCP stdio).
- Content-addressed receipts are tamper-evident, not signed/witnessed. Refusals
  are first-class.

## Verify before continuing
`.\.venv\Scripts\python.exe -m pytest -q --basetemp .pytest_tmp`
(known-good **206 passed** as of 2026-07-16, ~133s, ~218 warnings. The suite is
slow, not hung; on Windows the `--basetemp` flag avoids the default-tempdir
PermissionError.)

## Continuation prompt (paste into the fresh session)
Continue noesi from `SESSION_HANDOFF.md` (this file) and `docs/MANUAL.md` (the
canonical manual). The human-in-the-loop audit workflow is built, committed, and
verified (206 tests). The next milestone is the independently authored field
engagement: external CSV exports + a completed
`docs/field_engagement_manifest.template.json`, validated with
`python -m noesis.audit.field_intake`, served with
`python -m noesis.audit.engagement_view --serve --manifest <manifest.json>`,
reviewed by an external auditor. Do not manufacture "independent" evidence in
this repository; if external files are absent, state what is required and limit
work to preparation that materially helps the pilot. Let field-observed failures
choose the next engineering phase; don't add KOMPOSOS math families ahead of a
field-observed need.
