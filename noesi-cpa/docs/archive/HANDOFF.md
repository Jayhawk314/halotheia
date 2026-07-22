# noesi handoff: AERO DRIFT, repository-native SEAM/CLASH, AP, and audit

> **Archived 2026-07-17 (historical).** Current entry point: `SESSION_HANDOFF.md`;
> canonical manual: `docs/MANUAL.md`. This file documents the earlier
> monitor-kernel era (AERO DRIFT / SEAM / AP), superseded by the audit product.

Copy this whole file into the next agent if context is lost.

## Workspace

- Active workspace: `C:\Users\JAMES\github\noesi`
- Python with uxok: `C:\Users\JAMES\github\noesis\.venv\Scripts\python.exe`
- Sibling domain repos:
  - `C:\Users\JAMES\github\KOMPOSOS-ENRICH` (authoritative GRID root)
  - `C:\Users\JAMES\github\KOMPOSOS-GRID` (older compatible checkout)
  - `C:\Users\JAMES\github\KOMPOSOS-SEC-master`
  - `C:\Users\JAMES\github\KOMPOSOS-IV-CHEM`
  - `C:\Users\JAMES\github\KOMPOSOS-SILICON`
- The active `noesi` folder currently has no `.git` directory, so there is
  no local git diff or commit history for these edits.
- The sibling ENRICH/GRID, SEC, CHEM, and SILICON repositories were read and
  executed but not changed.

## Current snapshot — 2026-07-13

- Current full noesi regression: 57 tests passed in 17.61 seconds. Subsequent
  changes were documentation and external-data acquisition only.
- The audit package reports 17/17 unique seeded exception targets at precision
  1.00 and recall 1.00, plus 1/1 seeded advisory signal among 10 review flags.
  Combined reconstruction coverage is 18/18.
- The official Armond Dalton ACL sample archive is present locally: 232 files,
  21,714,823 bytes, SHA-256
  E4FAAECDD09432B7179BF7E1F6AE715406BFB630CD451006BC4BF543024B9DC6.
- The first external-data audit has run on Schmidt Cash Disbursements. It
  loaded 735 of 736 payments totaling $997,424.64, skipped one negative
  reversal, ran amount/date duplicate and split checks, and selected zero
  candidates under default policy. Missing invoice/PO/receipt fields disabled
  stronger checks. Benford MAD was 0.0208995 (advisory nonconformity).
- Immediate next task: implement a small ACL project-layout plus FIL reader,
  using DigiLink's 59-row saved JSON result as the first reproducibility oracle,
  then unlock Metaphor, Cypress, and Rockwood. Do not call saved outliers fraud
  labels.
- A concise agent-facing summary is in CLAUDE_HANDOFF.md; this file remains the
  detailed source of truth.

## Original direction

Claude built AERO as the DRIFT worked example:

- pure synthetic run-to-failure benchmark;
- flight-condition-matched healthy baseline with refusal off-envelope;
- uxok reader, baseline, drift judge, host, and JSONL receipts.

The first real-HDF5 reader was not production-safe: it treated every 1 Hz row
as a flight cycle, ignored A's actual cycle and health-state columns, derived
onset incorrectly, loaded full telemetry arrays, and kept the synthetic
120-cycle baseline even though N-CMAPSS units average far fewer flights. Those
issues are corrected below.

Claude then started SEAM as one scalar CLASH checker with synthetic GRID- and
SEC-shaped generators. That mechanism worked, but the abstraction was too
broad.

## Critical architectural correction

The existing repositories do not share one meaning of agreement:

- KOMPOSOS-ENRICH owns the authoritative `GridCoherenceChecker`. It compares plant/BA
  sections using relative discrepancy and returns `GLUE`, `TENSION`, or
  `CONTRADICT`. It also has facility crosswalk, pushforward, and sheaf-audit
  stages that must not be bypassed by a generic z-score.
- KOMPOSOS-SEC already owns `GrayCategoryLayer`. It compares structured
  `TwoCellProxy` paths and returns a `Modification` with
  `is_coherent`, `gap_type`, location, and an optional Gray witness. This
  cannot honestly be flattened into two floats.
- KOMPOSOS-IV-CHEM already owns `run_compatibility_workflow`. It returns a
  native interface decision, component scores, typed-morphism adjustments,
  calibration, ZFC constraint summary, ensemble evidence, optional MD result,
  and a separate Gray strategy-coherence result. Material incompatibility and
  reasoning-path incoherence are distinct seams and receive distinct records.
- KOMPOSOS-SILICON is a portfolio, not one checker. Its native CLASH policies
  are multi-view H0/H1 fidelity plus a specificity-weighted trust gate,
  double-patterning two-colorability corroborated by BFS and a signless
  Laplacian, and semiconductor interfaces gated by physics + COG +
  HonestyGate. Its reliability/hotspot outputs are static or counterfactual
  design risk, not observed degradation, so they are not mislabeled as DRIFT.

Therefore the reusable noesis core is:

```text
domain-native checker -> canonical SeamVerdict -> validate -> dedupe -> receipt
```

The definition of agreement is a third swappable domain policy. The fixed
layer is source lifecycle, refusal vocabulary, canonical evidence, runtime
deduplication, and durable receipts.

## What is implemented

### Canonical and external bridge

- `noesis/seam/verdict.py`
  - Canonical verdicts: `AGREE`, `TENSION`, `CLASH`, `ORPHAN`,
    `AMBIGUOUS`, `ERROR`.
  - Validates keys, sources, finite scores, and JSON evidence.
  - Carries schema `noesis-seam-verdict-v1`.
  - Computes a SHA-256 content receipt; altered serialized content is rejected.
- `noesis/seam/external.py`
  - GRID now defaults to `KOMPOSOS-ENRICH`, with
    `KOMPOSOS_ENRICH_ROOT` as the primary override and
    `KOMPOSOS_GRID_ROOT` retained as a legacy override.
  - Other overrides are `KOMPOSOS_SEC_ROOT`, `KOMPOSOS_CHEM_ROOT`, and
    `KOMPOSOS_SILICON_ROOT`.
  - Runs each repo in an isolated child interpreter.
- `noesis/seam/external_runner.py`
  - Isolation is intentional because sibling repos expose overlapping
    top-level packages such as `core`; loading them together is unsafe.
  - GRID modes:
    - `fixture`: real `GridCoherenceChecker` on its locked synthetic pair.
    - `pipeline_fixture`: level 0, native facility crosswalk, level 1, and
      native sheaf audit.
    - `files`: real eGRID and EIA-923 workbook loaders followed by the same
      native pipeline. Inputs are loaded exactly once.
    - The coherence, crosswalk, sheaf, eGRID, EIA-923, and synthetic-source
      files used by noesis were hash-compared between ENRICH and the older
      GRID checkout and are byte-identical. The authority correction changes
      the repo path, not the verified GRID outputs.
  - SEC modes:
    - `fixture`: real `GrayCategoryLayer` on one clean pair plus privilege,
      lifetime, and missing-synchronization fixtures.
    - `path`: real `MythosRace.scan_path()` on a file or directory,
      preserving each `VulnerabilityCandidate` and Gray proof.
  - CHEM modes:
    - `fixture`: the real shared compatibility workflow for NMC811+LLZO and
      NMC811+Li3PS4.
    - `pair`: an arbitrary material pair with native domain resolution or an
      explicit bridge domain plus compatibility context.
    - Each pair emits an interface verdict and a separate native Gray
      strategy-coherence verdict.
    - The interface evidence preserves calibration, component scores, typed
      morphisms, ZFC constraints, ensemble output, and any MD result.
    - Every receipt states that this workflow's `run_zfc_summary` derives
      constraints from the same bridge `score_all` output. It is logical
      verification, not an independent measurement; the adapter does not
      fabricate a HOLLOW/ORPHAN verdict.
  - SILICON modes:
    - `fixture`: clean/cyclic fidelity nerves, path/triangle
      double-patterning graphs, and good/bad semiconductor interfaces.
    - `fidelity_files`: native Verilog/DEF/SPEF coherence with optional
      LEF/VCD, followed by `trust_fidelity_divergences`.
    - `dp_gds`: native GDS layer decomposability plus
      `trust_dp_conflicts` for corroborated conflict regions.
    - `material_pair`: native `verdict_for_interface`.
    - Native TRUSTED obstruction -> CLASH; UNCORROBORATED/HOLLOW ->
      AMBIGUOUS. Native material REJECT -> material-seam CLASH; material
      HOLLOW -> AMBIGUOUS.
    - Supplied fidelity artifacts are `unverified_artifact` until the adapter
      validates SILICON's receipt-manifest hashes. GDS results remain
      `structural_only`, not foundry EPE.
  - GRID coverage differences are explicitly emitted as `ORPHAN`; the native
    overlap-only checker otherwise treats disjoint coverage as vacuously
    coherent.

### Living uxok layer

- `noesis/seam/plugins/external_reader.py`
  - BLANK repository adapter organ; runs GRID, SEC, CHEM, or SILICON and emits
    canonical candidates.
- `noesis/seam/plugins/ledger.py`
  - FIXED honesty organ; validates, deduplicates during the organism lifetime,
    receipts every verdict, and emits accepted/rejected events.
- Adapter/configuration failures are canonical `ERROR` candidates and are
  receipted before the stream closes.
- `noesis/seam/host.py`
  - Runs any of the four domains through uxok and appends to
    `state/seam_receipts.jsonl`.

### Scalar mechanism retained and hardened

- `noesis/seam/first_result.py` now says explicitly that GRID and SEC are
  synthetic data shapes, not repository integrations.
- Duplicate or unexpected source records now return `AMBIGUOUS` rather than
  silently selecting the first two.
- Numeric readings reject empty keys/sources, NaN/infinity, and nonpositive
  scales.
- `noesis/seam/domains.py` is labeled as synthetic-only.

### AERO real-ingestion correction

- Added `noesis/aero/ncmapss.py`.
  - Requires named W/X_s/A/Y and W_var/X_s_var/A_var datasets.
  - Resolves unit, cycle, and hs by A_var name.
  - Scans A in bounded chunks and slices W/X one flight at a time.
  - Requires contiguous (unit, cycle) groups and consistent hs/RUL rows.
  - Aggregates variable-length 1 Hz flights to one median/mean cycle summary.
  - Derives observed onset from hs=1 -> hs=0 and end of life from the invariant
    cycle+RUL label.
  - Keeps onset unknown when a truncated split remains healthy.
- `HealthyBaseline` now standardizes condition channels internally before
  ridge/Mahalanobis calculations; real altitude can no longer swamp Mach.
- Real host mode defaults to 10 early reference flights, supports dev/test and
  median/mean aggregation, and keeps the synthetic default at 120.
- Synthetic condition/sensor names now match N-CMAPSS's 4 W and 14 X_s names,
  while docs explicitly say the fixture does not reproduce 1 Hz sampling.

### Packaging, docs, tests

- Added NumPy as a declared dependency; optional groups are `aero`
  (`h5py`) and `grid` (`pandas`, `openpyxl`).
- Added `noesis/seam/README.md` and root run commands.
- Added `noesis/seam/production_result.py` and
  `tests/fixtures/sec_scan_target.py`.
- Added `tests/test_seam.py`: 22 SEAM tests covering scalar controls,
  ambiguity/refusal, schema and receipt tampering, all repository fixtures,
  full GRID pipeline stages, SEC path proofs, CHEM native interface/ZFC/Gray
  evidence, SILICON fixture/real-artifact/material modes, living hosts, and
  durable errors.
- Expanded `tests/test_aero.py` to 8 tests, including named/shuffled A columns,
  real flight grouping, chunk-boundary groups, RUL/schema refusals, and
  real-unit baseline scaling.

## Verified results

Use the uxok environment:

```powershell
& C:\Users\JAMES\github\noesis\.venv\Scripts\python.exe -m noesis.seam.first_result
& C:\Users\JAMES\github\noesis\.venv\Scripts\python.exe -m noesis.seam.repository_result
& C:\Users\JAMES\github\noesis\.venv\Scripts\python.exe -m noesis.seam.production_result
& C:\Users\JAMES\github\noesis\.venv\Scripts\python.exe -m noesis.aero.first_result
& C:\Users\JAMES\github\noesis\.venv\Scripts\python.exe -m noesis.seam.host --domain grid
& C:\Users\JAMES\github\noesis\.venv\Scripts\python.exe -m noesis.seam.host --domain sec
& C:\Users\JAMES\github\noesis\.venv\Scripts\python.exe -m noesis.seam.host --domain chem
& C:\Users\JAMES\github\noesis\.venv\Scripts\python.exe -m noesis.seam.host --domain chem --mode pair --material-a NMC811 --material-b Li3PS4 --material-domain battery
& C:\Users\JAMES\github\noesis\.venv\Scripts\python.exe -m noesis.seam.host --domain silicon
& C:\Users\JAMES\github\noesis\.venv\Scripts\python.exe -m pytest -q
```

Latest verified output:

- Scalar synthetic mechanism: PASS for generic, GRID-shaped, and SEC-shaped
  fixtures; merged-control recall is 0.00.
- AERO synthetic DRIFT: detection 1.00, median lead 64 cycles, false alarms
  0%; naive flight-unaware control false alarms 100%.
- Repository-native GRID: precision 1.00, recall 1.00, 56 AGREE, 8 CLASH,
  16 ORPHAN, now executed from `KOMPOSOS-ENRICH`.
- Repository-native SEC: precision 1.00, recall 1.00, 1 AGREE, 3 CLASH; all
  three native gap types match their locked expected types.
- Production-shaped GRID fixture: level-0 precision/recall 1.00/1.00; native
  stages `level0,level1,sheaf`; one accepted crosswalk; seven remaining
  level-1 clashes; global sheaf CLASH with energy leak 1.473.
- Production-shaped SEC path fixture: one native
  `privilege_non_commute` finding with its proof preserved.
- Repository-native CHEM fixture: precision/recall 1.00/1.00 against two
  locked expected seams; two AGREE and two CLASH records.
- Direct CHEM pair: NMC811+Li3PS4 is native interface CLASH at calibrated
  compatibility probability 0.0714, with
  `electrochemical_stability_veto`; its separate native Gray strategy
  coherence record is CLASH with six gaps. NMC811+LLZO is interface AGREE at
  0.9412 with coherent reasoning on the fixture.
- Repository-native SILICON fixture: precision/recall 1.00/1.00; 3 AGREE,
  4 CLASH, and 3 AMBIGUOUS. The cyclic nerve is H0=1/H1=1; its broad per-net
  signals correctly remain uncorroborated. The triangle is non-two-colorable
  and its component is TRUSTED. GaN/AlGaN is AGREE; GaN/GaAs is native REJECT
  mapped to CLASH.
- Production-shaped SILICON on the local ORFS artifacts: global three-view
  fidelity AGREE at H0=1/H1=0 with pair agreement 1.0, plus 25 TRUSTED
  localized coverage divergences. GDS layer 13 is CLASH with 1,890 features,
  19 native conflicts, 14 TRUSTED regions, and 3 AMBIGUOUS regions; BFS and
  spectral methods agree.
- Focused SEAM suite: `22 passed`.
- Full noesi suite after SILICON integration: `40 passed`.

Pytest needed to run outside the managed filesystem sandbox because its
`tmp_path` fixture writes under the user Temp directory. This was an
environment permission issue, not a test failure.

## New native domain: forensic AP-recovery (`noesis/ap/`)

Added 2026-07-12 as a new CLASH domain (not an external-repo bridge — native to
noesi). Points the monitor pattern at accounts-payable recovery auditing:
duplicate payments, split/structured payments, overbills, and unsupported spend.

- Pure core: `model.py` (`canonical_invoice` — collapses invoice reformatting so
  reformatted duplicates share one identity, coincidences stay distinct),
  `synthetic.py` (register with locked injected leaks), `checks.py`
  (`recover` = seam-aware pass; `naive_controls` = ERP exact-match + totals-tie),
  `score.py`, `first_result.py`.
- `verdicts.py` maps each finding into the canonical `SeamVerdict` (CLASH for
  duplicate/split/overbill, ORPHAN for no-PO/no-receipt), so AP is receipted and
  deduped by the same fixed ledger as GRID/SEC/CHEM/SILICON.
- Verified: `python -m noesis.ap.first_result` PASS — precision 0.99 / recall
  1.00; recovers $758k of $758k at risk vs the naive ERP control's $56k (recall
  0.19). `tests/test_ap.py`: 5 tests. Full suite: `45 passed`.
- Thesis is the SEAM thesis in accounting: a netted subledger hides a duplicate
  sitting in both sides, so a totals reconciliation can never find it.
- Next: run the same detectors over public government vendor payments
  (USAspending / state comptroller open data) for a real, non-synthetic
  duplicate/split scoreboard; optionally add a uxok host + ledger receipts.
- Honest limit: `SPLIT` is a ~0.9-precision review-candidate detector by design
  (structuring vs a busy vendor's legitimate same-day invoices); it flags for a
  human, it does not conclude. Real client books are confidential, so this proves
  the mechanism, not field accuracy.

## New native package: reconstructed audit benchmark (`noesis/audit/`)

Claude added a whole-company-shaped audit package and reported “18/18 caught,
0 FP.” Codex independently audited the implementation on 2026-07-12 and kept
the useful package while correcting the metric boundary:

- `python -m noesis.audit` is the single CLI; `run_audit(build_apollo())`
  is the pure API. The report now includes canonical
  `noesis-seam-verdict-v1` receipt dictionaries.
- The defensible split on the bundled reconstruction is **17/17 seeded
  exception targets**, 18 exception finding instances, 0 false-positive
  exception findings, precision 1.00 / recall 1.00; plus **1/1 seeded advisory
  signal** among 10 review flags. Combined local answer-key coverage is 18/18.
  `JE-1` is advisory journal-entry screening, not a recompute exception.
- `report["answer_key_coverage"]`, `report["exception_totals"]`, and
  `report["advisory_coverage"]` keep those claims separate.
  `report["totals"]` remains a compatibility alias for answer-key coverage.
- Date-sensitive detectors now use `Engagement.fye` instead of a hard-coded
  2014 year-end.
- A mutation test removes every `_ms` truth tag and proves the same records
  are still selected; labels annotate already-made findings for grading and do
  not drive detector decisions.
- The package is a **local reconstructed mechanism benchmark**, not validated
  Apollo Shoes ground truth. No licensed casebook or source-to-label
  provenance manifest is checked in, so the exact 18-label manifest must not be
  described as independently verified.
- `state/audit_receipts.jsonl` is a deterministic, content-addressed snapshot
  overwritten by each CLI run. It is not signed, append-only, immutable, or
  independently witnessed.
- The fixture schema is complete, but there is no general schema/coverage gate
  yet. Missing required fields can raise `KeyError`; real books need an
  explicit normalizing adapter and a separately maintained blind answer key
  before precision/recall means anything.
- Focused audit suite: **11 passed**. Full noesi regression after the semantic
  corrections: **57 passed in 17.61s**.

Primary files: `noesis/audit/run.py`, `engagement.py`, `modules.py`,
`reconstruct.py`, `README.md`, and `tests/test_audit.py`.

### Free audit corpus acquired

On 2026-07-12, Codex downloaded the publicly linked Armond Dalton ACL sample
archive from the publisher's official sample-data page. It is stored locally
under `data/external/audit/acl_sample/` and excluded from version control.

- Original ZIP: 21,714,823 bytes, 232 entries.
- SHA-256:
  `E4FAAECDD09432B7179BF7E1F6AE715406BFB630CD451006BC4BF543024B9DC6`.
- Contents include Metaphor, Cypress PCards, DigiLink Travel, Rockwood
  whole-company transaction tables, and focused inventory/payroll/AP cases.
- Immediately portable: two CSV files and DigiLink JSON results. Most other
  records are ACL `.FIL`, legacy Excel, or Access data and need an adapter.
- The archive has saved analytic outputs, but they are procedure-selection
  oracles—not verified fraud labels.
- Full source, licensing caution, content inventory, and recommended adapter
  order are in
  `data/external/audit/acl_sample/PROVENANCE.md`.
- Oceanview, Waren/SUA, Biltrite, and Winery were not downloaded because no
  first-party free archive was confirmed. Do not use document-sharing or
  solution-manual mirrors.
- The first external-data run is already possible on Schmidt Cash
  Disbursements: 735 of 736 payments loaded, amount/date duplicate and split
  checks ran, and zero candidates were selected under default policy. Missing
  invoice/PO/receipt fields correctly disabled stronger checks. A separate
  advisory Benford screen gave MAD 0.0208995 (nonconformity); neither result is
  a fraud conclusion. Exact command and boundaries are in PROVENANCE.md.

## Honest limits

- GRID real-file mode exists for eGRID/EIA-923, but no federal workbooks are
  bundled and the active uxok venv does not currently have the optional
  pandas/openpyxl input dependencies installed. EIA-930/BA level 2 is not yet
  exposed by this adapter.
- SEC path mode exists for files/directories, but it is a one-shot
  `MythosRace` scan, not periodic `GrayCoherenceRuntime` operation and not
  the full ZFC + `MythosShield` finding stream.
- CHEM pair mode is a production-shaped call into the real shared service, but
  its locked examples are curated repository cases, not a fresh blind or
  laboratory dataset. CHEM's own `CURRENT_STATE.md` says no compatibility
  dataset is currently blind and the Q10 labels remain sealed. The adapter
  proves contract preservation and durable monitoring, not new predictive
  accuracy.
- CHEM's compatibility `run_zfc_summary` derives constraints from the same
  domain scorer output. Treat its vetoes as a logical audit of the supplied
  scores, not independent physical corroboration. The optional MD evidence
  also records whether a trajectory was actually measured; a heuristic
  no-GROMACS fallback is not promoted to measured verification.
- SILICON's file adapters preserve native results but currently do not verify
  `docs/receipts_manifest.json`; therefore arbitrary supplied EDA files are
  `unverified_artifact`, even when the sibling repo knows how to establish a
  stronger tier. The GDS adapter is structural decomposability, not
  foundry-signoff or fabricated-silicon evidence.
- SILICON's global H0/H1 fidelity result and localized coverage divergences are
  different claims: a connected obstruction-free artifact nerve can coexist
  with trusted nets present in only a subset of views. Do not collapse them.
- SILICON reliability/hotspot scores are not DRIFT. A real DRIFT adapter would
  need a time-ordered sequence of design revisions or operational telemetry,
  a baseline, and measured change labels.
- ENRICH's `domains/nuclear` is not integrated as a production noesis domain.
  Its checked-in inputs are a six-node hard-coded synthetic baseline and two
  editable CSV templates, not an independently sourced enrichment dataset.
  Current direct execution returns curvatures 0.50/0.75, while the committed
  comprehensive report contains older 0.25/0.50 values; the live bottleneck
  tool and action portfolio also use different thresholds. The focused sibling
  nuclear pytest target currently fails during package collection, although
  direct module calls execute. Do not promote these scenarios into nuclear
  CLASH/DRIFT receipts until the contract and provenance are repaired.
- The bridge proves protocol compatibility and durable hosting, not field
  accuracy.
- AERO's real HDF5 contract is now schema-checked and memory-bounded, but no
  N-CMAPSS file is bundled, h5py is not installed in the active venv, and no
  real-file detection metric has been produced. Median/mean flight summaries
  can hide phase-local signatures; the next stronger design should aggregate
  condition-matched 1 Hz residuals once per flight.
- The ledger deduplicates across the lifetime of a running uxok organ and
  across hot-swap state restoration. It does not yet reload prior receipt IDs
  from JSONL on a fresh process.
- `state/seam_receipts.jsonl` contains demo receipts from manual host runs and
  is append-only.

## Next work, in order

Before the older domain backlog below, finish the newly available audit-data
path:

1. Add a read-only ACL project-layout reader and support the verified ASCII
   fixed-width FIL tables first. Identify and refuse unknown/native FIL
   variants instead of assuming one encoding.
2. Reproduce DigiLink's supplied 59-row outlier selection from source data and
   preserve the supplied parameters in receipts.
3. Add Metaphor acceptable/unacceptable-code and Cypress prohibited-merchant
   adapters.
4. Map Rockwood's multi-cycle tables into Engagement with an explicit coverage
   report; do not manufacture precision/recall without independent labels.

1. Add repository-side JSON export contracts or stable CLI adapters. Prefer
   adding tiny exporters in each domain repo over importing their internal
   dataclasses forever.
   - For ENRICH nuclear specifically: define one canonical result object,
     cite/version the civilian supply-chain inputs, unify the bottleneck
     threshold, regenerate stale reports, repair pytest collection, and add a
     falsifiable control. Keep operational enrichment/centrifuge-design detail
     out of scope.
2. Extend GRID files mode through its existing EIA-930 BA pushforward and
   level-2 footprint repair/review artifacts. Keep measurement, proxy, and
   structural claims separated.
3. Wrap `GrayCoherenceRuntime.scan_now()` for repeated SEC scans and consume
   full `ScanResult.report.findings` when a configured `MythosShield` is
   available. Absence of findings is not an item-level `AGREE`.
4. Add real-data scoreboards:
   - GRID: planted corruptions plus known crosswalk corrections on real public
     source snapshots; report precision/recall and orphan coverage.
   - SEC: labeled safe/vulnerable code corpus; report by gap type and false
     positives, not only aggregate recall.
   - CHEM: freeze and score a de-duplicated blind compatibility set, or use an
     external experimental interface dataset. Keep calibration, physical
     vetoes, Gray strategy gaps, and measured-vs-heuristic MD evidence
     separately reported.
   - SILICON: validate file hashes against its committed receipt manifest,
     then preserve the sibling's measured/tool-artifact tier. Add labeled
     injected fidelity corruptions and GDS conflict controls if adapter-level
     precision/recall beyond the locked mechanism fixture is desired.
5. Install `.[aero]`, run one NASA N-CMAPSS dev file, and report detection,
   onset alignment, false alarms, and refusal rate by flight cycle. Compare
   cycle-summary aggregation with 1 Hz residual-then-flight aggregation before
   calling the real reader validated.
6. Reload prior receipt IDs on process startup if cross-process deduplication
   is desired; currently dedupe survives hot swap but not a fresh process.

## One-sentence continuation prompt

Continue from `C:\Users\JAMES\github\noesi\HANDOFF.md`. Preserve the
repository-native GRID/SEC/CHEM/SILICON policies and the canonical seam ledger.
Next, add a real N-CMAPSS run, GRID's EIA-930 level-2 pipeline, SEC's repeated
`GrayCoherenceRuntime.scan_now()` bridge, a frozen blind CHEM scoreboard, or
SILICON receipt-manifest validation. Do not replace a domain policy with the
scalar demo, call a zero-finding SEC scan proof of safety, call scorer-derived
CHEM ZFC constraints independent physical evidence, or call SILICON static
risk DRIFT. GRID's authoritative root is KOMPOSOS-ENRICH; its nuclear folder is
still a synthetic, internally inconsistent prototype and must not be presented
as validated enrichment data. Treat `noesis.audit` as a reconstructed
mechanism benchmark: keep exception scoring separate from advisory coverage,
and do not call its local 18-label manifest verified Apollo ground truth.
