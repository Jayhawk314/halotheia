# Claude handoff — noesi current state

> **Archived 2026-07-17 (historical).** Current entry point: `SESSION_HANDOFF.md`;
> canonical manual: `docs/MANUAL.md`. This is a per-commit changelog up to the
> ~109-passed era; `HANDOFF.md` holds the earlier detailed history and caveats.

## Workspace and runtime

- Workspace: C:\Users\JAMES\github\noesi
- Python/uxok interpreter:
  C:\Users\JAMES\github\noesis\.venv\Scripts\python.exe
- The noesi folder has no local .git directory.
- Sibling KOMPOSOS repositories were inspected and executed but not modified.

Authoritative sibling roots:

- GRID and civilian supply-chain prototype:
  C:\Users\JAMES\github\KOMPOSOS-ENRICH
- SEC: C:\Users\JAMES\github\KOMPOSOS-SEC-master
- CHEM: C:\Users\JAMES\github\KOMPOSOS-IV-CHEM
- SILICON: C:\Users\JAMES\github\KOMPOSOS-SILICON

## What was accomplished

1. AERO DRIFT

- Built the fixed monitor core plus N-CMAPSS reader and healthy-baseline organs.
- Synthetic mechanism benchmark detects every engine, median lead 64 cycles,
  with zero false alarms; the naive control false-alarms on every engine.
- Real HDF5 loading is schema-checked and memory-bounded, but no real NASA file
  has been run yet.

2. Canonical SEAM/CLASH

- Added noesis-seam-verdict-v1 with AGREE, TENSION, CLASH, ORPHAN, AMBIGUOUS,
  and ERROR, plus SHA-256 content receipts.
- Added isolated repository-native adapters for GRID, SEC, CHEM, and SILICON.
- Preserve each domain's native agreement policy; do not replace them with the
  old scalar z-score demo.

3. Domain corrections

- GRID defaults to KOMPOSOS-ENRICH. The legacy KOMPOSOS_GRID_ROOT override is
  still accepted.
- ENRICH nuclear inputs are synthetic templates, with stale report values and
  inconsistent thresholds. They are quarantined from production receipts.
- CHEM scorer-derived ZFC constraints are logical audits, not independent
  physical evidence.
- SILICON static reliability/hotspot risk is not temporal DRIFT.
- A zero-finding SEC scan is not proof of safety.

4. AP recovery

- Added duplicate, split, overbill, missing-PO, and missing-receipt checks,
  canonical receipts, a synthetic scoreboard, and a generic CSV reader.
- Synthetic benchmark: precision about 0.99, recall 1.00, $758,245 recovered
  versus $56,333 for the naive control.

5. Whole-company-shaped audit package

- Added noesis.audit with revenue/AR, inventory, payables, payroll, fixed
  assets, financing, cash, journal-entry screening, analytics, Benford, and
  canonical receipts.
- Corrected Claude's original 18/18 exception claim. The defensible split is
  17/17 unique seeded exception targets at precision 1.00 and recall 1.00,
  plus 1/1 seeded advisory signal among 10 review flags. Combined local
  reconstruction coverage is 18/18.
- Truth tags do not drive detection; tests remove all tags and select the same
  records. Fiscal year is parameterized.
- This is a local reconstructed benchmark, not verified Apollo Shoes ground
  truth and not a CPA opinion.

6. Free external audit data

- Downloaded the official Armond Dalton ACL sample archive from:
  https://new.armonddalton.com/acl-sample-data/
- Local root:
  data\external\audit\acl_sample
- Archive: 21,714,823 bytes, 232 entries.
- SHA-256:
  E4FAAECDD09432B7179BF7E1F6AE715406BFB630CD451006BC4BF543024B9DC6
- Contents include Metaphor, Cypress PCards, DigiLink Travel, Rockwood, and
  focused inventory/payroll/cash/AP exercises.
- Archive and extraction are gitignored. The publisher exposes a public
  download but states no redistribution license; do not repackage or publish.
- Full provenance is in
  data\external\audit\acl_sample\PROVENANCE.md.

7. First external-data run

Command:

    python -m noesis.ap.audit --file "data\external\audit\acl_sample\extracted\Input Data\Schmidt Cash Disbursements.csv" --vendor VENDOR_NAM --amount CHECK_AMT_ --date DATE1

Result on 2026-07-13:

- 736 rows; 735 positive payments loaded.
- Positive total: $997,424.64.
- One Crown Plaza reversal for negative $308.63 skipped.
- Amount/date duplicate review and split-payment checks ran.
- Zero candidates under the default 14-day/$5,000 policy.
- Invoice-keyed duplicate, overbill, PO, and receipt checks refused because the
  source lacks those fields.
- First-digit MAD: 0.0208995, advisory nonconformity.
- Zero candidates is not proof of cleanliness; Benford nonconformity is not
  proof of fraud.

## Verification

- Focused audit tests: 11 passed.
- Last full noesi suite: 57 passed in 17.61 seconds.
- Use the sibling noesis virtual environment because default Python lacks uxok.
- Full pytest may need normal Windows Temp access for existing async tmp_path
  tests; sandbox permission errors are environmental, not test failures.

## Immediate next task

Build a read-only ACL project-layout plus FIL reader under noesis/audit.

Recommended order:

1. **DONE (2026-07-13).** Parse ACL table layouts and the ASCII fixed-width FIL
   tables without executing ACL scripts. Explicitly identify and refuse
   unknown/native FIL variants instead of assuming all 112 tables share one
   encoding. — Implemented in `noesis/audit/acl.py`: `parse_layout`,
   `read_fil`, `read_table`. Decodes ASCII/NUMERIC/DATETIME/LOGICAL text fields;
   **refuses** native `ACL`-binary computed columns (returns None + records them
   in `coverage.fields_refused`), refuses non-ASCII encodings, and refuses a
   file whose byte length is not a whole number of records. Command log (`~`
   lines) preserved as provenance.
2. **DONE (2026-07-13).** Use DigiLink's saved outlier table as a reproducibility
   oracle. — The saved result is `.fil`+`.layout` (ACL also dumps a `tabledata`
   JSON under `dv_temp/`). The reader reproduces all 59 rows; every one of the
   1534 decodable cells (26 text columns × 59 rows) matches the ACL JSON export
   exactly, and the 5 `ACL`-binary columns are refused. `tests/test_acl.py`: 6
   tests (deterministic committed fixture + corpus-gated oracle test that skips
   when the gitignored corpus is absent). Full suite: 69 passed.
3. **DONE (2026-07-13).** Add Metaphor policy-code and Cypress prohibited-merchant
   adapters. — `noesis/audit/policy.py`. Two mirror-image code-policy seams
   against archive-supplied authoritative references:
   - **Cypress denylist**: PCard transaction whose `MerchCode` is on
     `ProhibitedMerchantCodes` -> CLASH. Real run: 33,558 txns, 631 prohibited
     codes, **8 CLASH** ($175.76 at prohibited merchants: 6 service stations, 1
     duty-free, 1 health/beauty).
   - **Metaphor allowlist**: `Metaphor_Trans_2018` product not in
     `Metaphor_Inventory_2018` catalog -> ORPHAN. Real run: 339 txns, **3 ORPHAN**
     (all cite phantom product `030305603`).
   - Pure cores `merchant_policy_verdicts` / `product_code_verdicts` are unit-
     tested on synthetic records; corpus loaders `cypress_prohibited_merchants` /
     `metaphor_invalid_product_codes` read the real `.ACL` project tables.
   - Required extending `acl.py`: added `parse_acl_project` / `read_project_table`
     for embedded `^LAYOUT` blocks in `.ACL` files (source tables ship no
     standalone `.layout`), added the `PRINT` print-image numeric type, and made
     `DATETIME` parse a leading date past a trailing time.
   - `tests/test_policy.py`: 5 tests (3 deterministic + 2 corpus-gated). Full
     suite: 74 passed.
4. **DONE (2026-07-13).** Map Rockwood's customers/vendors/inventory/invoices/
   payroll/PO/sales/shipment tables into an Engagement with explicit coverage and
   refusal. — `noesis/audit/rockwood.py` + `rockwood_result.py`. Maps 17 project
   tables into an `Engagement` (answer_key=[], reconstructed=False, FYE 2014).
   Rockwood has **no answer key**, so no precision/recall is claimed. The honest,
   label-free audit it supports is **referential integrity across subledgers**
   (child FK with no parent master -> ORPHAN): 14 joins run, **15 orphans**
   (8 payments with no voucher, 4 shipments to unknown customers, 2 shipments to
   unknown sales orders, 1 voucher with no PO), all sealed as canonical receipts.
   Coverage report states refused native columns (`Vouchers_items.item_number`,
   `Purchase_orders_items.line_number`) and refused procedures (Apollo recompute
   needs a GL trial balance; precision/recall needs labels; AP-recovery is
   supported but not yet wired). `python -m noesis.audit.rockwood_result`.
   `tests/test_rockwood.py`: 4 tests (2 deterministic + 2 corpus-gated). Full
   suite: 78 passed.
5. **DONE (2026-07-13).** Preserve supplied procedure parameters in every receipt.
   — `acl.read_parameters` parses the `.parameter` sidecar; `read_table` auto-loads
   it onto `AclTable.parameters` (DigiLink's 4 vars: v_Start_Date, v_End_Date,
   v_Min_Threshold, v_Num_Std_Dev_From_Mean), and `AclTable.procedure_log` exposes
   the ACL command log. Every emitted verdict now carries an `evidence.parameters`
   block describing the governing procedure config: policy adapters (mode/
   code_field/policy size), Rockwood referential integrity (the join spec), and
   the AP pass (key basis + overbill tolerance).

Also DONE (2026-07-13): **Rockwood AP-recovery pass** wired via `noesis.ap`
(`rockwood.ap_recovery`): duplicate payments (voucher-keyed) and voucher-vs-PO
overbill run on the real company; SPLIT and no-PO/no-receipt are refused with
reasons (Authorizations.limit is approval authority, not a split threshold).
Honest result: **0 duplicates, 0 overbills, $0 recovered — Rockwood is clean on
recovery dimensions**; its real findings are the 15 referential orphans. Full
suite: 81 passed.

Tool layer (2026-07-13, beyond the ACL steps): **reviewable verdict-ledger UI**
— `noesis/audit/ledger.py` (`python -m noesis.audit.ledger`) collects every
engagement's canonical receipts (Apollo + Cypress + Metaphor + Rockwood: 54
verdicts, 7 refusals) into one self-contained, theme-aware HTML page. Each row
expands to evidence + governing parameters + full SHA-256 receipt; a materiality
slider hides low-magnitude findings; a prominent "Refused / Not Concluded" panel
shows coverage refusals (the differentiator). `render(data, embedded=True)` emits
a shell-less fragment for publishing as an artifact. `tests/test_ledger.py`: 3
tests.

The ledger now also folds in the **public-data runs**: AP recovery + Benford on
the real Schmidt cash-disbursements CSV (735 payments, 0 duplicate findings, 2
refusals, Benford MAD 0.0209 -> TENSION advisory), and **live SEC EDGAR** fs
screens via an offline snapshot — `python -m noesis.audit.ledger --refresh-fs
AAPL MSFT XOM WMT KO NVDA --fy 2022` writes `state/fs_verdicts.json`, which
`collect()` reads. Live result folded in: AAPL/MSFT/WMT/KO AGREE, XOM ORPHAN
(incomplete inputs), NVDA beneish TENSION (M -1.657). The ledger now shows all
four verdict types on real data — 67 verdicts across 6 engagements, 9 refusals.
Full suite: 84 passed.

Operable tool (2026-07-13): **audit studio** — `noesis/audit/studio.py`
(`python -m noesis.audit.studio`, stdlib http.server, no new deps). A local
control panel where the levers **actually re-run the engine and re-seal every
receipt** — not client-side filtering. `collect(params=...)` threads live levers:
materiality floor (real cut on dollar exceptions; advisory TENSION always shown),
overbill tolerance (Rockwood voucher-vs-PO), duplicate window (Schmidt), Benford
marginal band (Schmidt). Verified: materiality 50k hides 45 exceptions (67->22),
Benford band 0.03 flips Schmidt TENSION->AGREE. `/api/run?<levers>` returns fresh
ledger JSON; the page re-renders. Honest note: duplicate-window and overbill-tol
stay clean across their range on this data (a real "no findings at any threshold"
result). `tests/test_studio.py`: 3 tests. Full suite: 87 passed. Tradeoff: a
local server is not a shareable URL like the static ledger artifact.

Auditor deliverable (2026-07-13): **disposition + Summary of Audit Differences**
— `noesis/audit/disposition.py` + studio integration. Each finding gets a
disposition (undisposed / cleared / unadjusted / adjusted / waived / follow_up)
persisted server-side by a stable finding id (engagement|domain|key) in
`state/dispositions.json` via `POST /api/dispose`. The SAD aggregates
**unadjusted** misstatements (one line per finding id — rows sharing a
misstatement sum into it) and concludes vs overall materiality (performance =
75%, clearly-trivial = 5%). The materiality lever now sets the clearly-trivial
cut (5% of materiality) rather than hiding below full materiality, so items
between trivial and materiality accumulate correctly. Verified live: disposing
Apollo's AR-1 (two rows, one id) yields one $275k SAD line; at $250k materiality
it concludes MATERIAL, at $500k IMMATERIAL. `tests/test_disposition.py`: 3 tests.
Honest limit: SAD aggregates magnitudes only — no income/BS bifurcation, no
over/understatement direction, all treated as factual (not projected). Full
suite: 90 passed.

AI-driveable (2026-07-13): **MCP interface** — `noesis/mcp/` (`tools.py` pure
functions + `server.py` FastMCP wiring; optional dep `mcp>=1.2`, added to
pyproject `[mcp]`). Seven tools let an agent drive the whole audit loop:
`list_engagements`, `run_engagement(materiality, overbill_tol, dup_window,
benford_marginal)`, `list_findings`, `get_finding`, `dispose_finding`,
`summary_of_audit_differences`, `screen_company(ticker, fy)`. Shares
`state/dispositions.json` with the studio, so agent and human see one engagement.
Verified: `mcp` installed in the noesis venv, server registers all 7 tools and
dispatches a `run_engagement` call returning the SAD. Register with
`claude mcp add noesi-audit -- python -m noesis.mcp.server`. `tests/test_mcp.py`:
6 tests (pure tools; server wiring needs the SDK). Full suite: 96 passed.

Real-client ingestion (2026-07-13): **general GL/CSV adapter** — `noesis/audit/gl.py`
(`python -m noesis.audit.gl --file client_gl.csv [--fye YYYY-MM-DD] [--<col> override]`).
Runs on **any** client's books, not just the ACL corpus. `detect_columns` maps
messy real headers (GL Account No. / Journal No / DR Amount / Entered By ...) to a
canonical ledger line via alnum-normalized synonyms; `load_gl` handles debit/credit
or signed-amount, many date formats, and reports coverage/refusal (never KeyError).
`analyze` runs the procedures the data supports — **ledger foots** (debits==credits),
**per-JE balance**, **JE risk** (SAS-99 flags: round-dollar/weekend/manual-source/
near-period-end/generic-memo/blank-user/sensitive-account), **Benford** (refused if
n<50) — each a sealed SeamVerdict, and refuses the rest with reasons. Honesty
refinements: manual-source flags only genuine manual patterns (AR/AP subledger codes
don't trip it); Benford gated on sample size. Verified on a messy fixture: 9 columns
detected, foots CLASH $100, JE-1003 out-of-balance CLASH, JE-9001 risk TENSION,
Benford refused. `tests/test_gl.py`: 6 tests (+ committed `tests/fixtures/gl_messy.csv`).
Full suite: 102 passed. Next: wire an ingested client file into the ledger/studio/MCP
as a selectable engagement (currently gl.py is standalone CLI + `ingest_file`).

Readiness build (2026-07-13): accessible / secure / human-in-the-loop / general.
Plan in `READINESS.md` (four tracks). Shipped:
- **General** — `collect(gl_files=[...])` ingests real client GL/TB CSVs as
  engagements; `studio --gl client.csv` runs the full operable loop on real books;
  MCP tool `audit_gl_file(path, fye)` lets an agent screen a client file. The
  operable suite now points at any client's books, not just the demo corpus.
- **Secure + human-in-the-loop** — `noesis/audit/trail.py`: a hash-chained,
  append-only, tamper-evident log of every disposition (the auditor's decisions).
  Wired into both dispose paths (studio `POST /api/dispose` actor="studio", MCP
  `dispose_finding` actor="agent"). `verify` detects alteration/insertion/deletion
  and reports where; CLI `python -m noesis.audit.trail`; MCP tool `verify_trail`.
  Local-first is the stated security principle (studio 127.0.0.1, MCP stdio,
  client data never leaves the machine). Next: sign the trail, encrypt at rest,
  and the no-cloud-data rule before extraction.
- MCP now exposes **9 tools** (added `audit_gl_file`, `verify_trail`).
- `tests/test_trail.py` (4), plus MCP + ledger additions. Full suite: 109 passed.
Still planned (not built): non-technical manual/glossary, packaging, trail
signing, document extraction via the agent path.

Deeper form of step 2 still open: reproduce the 59-row selection *from source*
(P_Expense_Details.FIL, 7138 records) by re-running the outlier procedure the
layout log records (per-category mean ± N std-dev on C_Trans_Amt, then the
`receipt <> "T" OR payment_type = "Cash"` filter), rather than just re-reading
the saved result. The source's computed C_Trans_Amt is native binary, so the
amount must be recomputed from `expense_amount`, not read.

Do not call supplied outlier selections verified fraud labels. Precision and
recall require independently maintained labels or a documented blind injection
experiment.

## Continuation prompt

Continue from C:\Users\JAMES\github\noesi\CLAUDE_HANDOFF.md and
HANDOFF.md. Implement the read-only ACL project-layout plus FIL reader, starting
with DigiLink's 59-row saved JSON result as a reproducibility oracle. Preserve
the canonical SeamVerdict envelope and every domain-native policy. Keep
exceptions separate from advisory risk, emit coverage/refusal for missing
fields, and do not promote tutorial outliers, ENRICH nuclear templates, CHEM
scorer-derived constraints, SILICON static risk, or zero-finding SEC scans into
stronger evidence than they are.
