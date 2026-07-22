# noesi-cpa — system footprint

*Written 2026-07-17. A complete map of what is on disk: which files are **active**
(code the running system executes) and which are **static** (data, vendored math,
generated output, docs). Companion to `ARCHITECTURE_MAP.md`, which judges
load-bearing vs relic; this doc is the inventory underneath that judgment.*

Definitions used here:

- **Active** — Python that runs as part of the product or is exercised by the test
  suite: reachable from a `python -m …` entry point or a `tests/` file.
- **Static** — bytes the system reads or emits but does not execute as product logic:
  vendored math, client/tutorial data, generated receipts and reports, docs.

## 1. The whole footprint at a glance

| Area | On disk | In git | Nature |
|---|---|---|---|
| `noesis/` (the package) | 2.8 MB, ~19,300 lines Py | 107 files tracked | **Active** — the system |
| `tests/` | 1.4 MB, ~4,600 lines Py | 40 files tracked | **Active** — 206 passing |
| `KOMPOSOS-V-base/` | 7.5 MB, ~76,500 lines Py | 324 files tracked | **Static** — vendored math, read-only (only 5 modules imported) |
| `data/` | 125 MB | 1 file tracked (`PROVENANCE.md`) | **Static** — external tutorial corpus, gitignored |
| `state/` | 1.1 MB | 0 (gitignored) | **Static, generated** — receipts, reports, HTML, live engagement |
| `docs/` | 256 KB | 15 files tracked | **Static** — manual, roadmaps, this doc, `archive/` |
| `.venv/` | large | 0 (gitignored) | **Static, generated** — the interpreter + editable install |
| root `*.md`, `pyproject.toml`, `.gitignore` | small | tracked | mixed — config + entry docs |

496 files are tracked in git; two-thirds of those (324) are the vendored KOMPOSOS
math. Client data, the venv, generated `state/`, and pytest caches are deliberately
**not** tracked (see `.gitignore`).

## 2. Active code — `noesis/` package

### 2.1 The audit product (`noesis/audit/`, 37 files, ~11,600 lines)

This is the system. Grouped by role, largest first within each group:

**Engagement workflow (the operable product path)**
| File | Lines | Role | Test |
|---|---|---|---|
| `engagement_view.py` | 1556 | Operable HITL UI + all workflow / dispose / evidence / lock / manifest-serve HTTP APIs | `test_engagement_view.py` |
| `workflow.py` | 724 | Persistent stage/risk/control/scope/completion state, evidence lifecycle, team separation-of-duties, sealed lock | `test_workflow.py` |
| `evidence_packet.py` | 495 | Sealed "receipt v2" packet + human workpaper, parity with the UI | `test_evidence_packet.py` |
| `procedures.py` | 358 | 11 versioned procedure contracts → executable/partial/blocked coverage + evidence requests | `test_procedures.py` |
| `procedure_execution.py` | 300 | Server-side hash/field verify + incremental executors; sealed immutable runs | `test_procedure_execution.py` |
| `ranking.py` | 280 | Materiality-weighted research-queue ranking | `test_ranking.py` |
| `field_intake.py` | 210 | External manifest validation + `--draft` from a folder; the field-pilot boundary | `test_field_intake.py` |
| `disposition.py` | 166 | Per-finding auditor judgment + Summary of Audit Differences | `test_disposition.py` |
| `trail.py` | 111 | Hash-chained tamper-evident decision trail | `test_trail.py` |
| `review.py` | 96 | Source-review register, run-review overlay, lock snapshot hash | `test_review.py` |

**Structural engines (full-population coherence)**
| File | Lines | Role | Test |
|---|---|---|---|
| `structural.py` | 1041 | Yoneda relational-twin detection on a local KOMPOSOS Category | `test_structural_audit.py` |
| `gl.py` | 366 | Ingest any client GL/TB CSV (column detection + coverage/refusal) | `test_gl.py` |
| `triage.py` | 345 | KOMPOSOS composition closure → sealed cleared batch vs research queue | `test_triage.py` |
| `fusion.py` | 317 | Dempster–Shafer per-entity fusion → belief/plausibility + conflict | `test_fusion.py` |
| `rockwood.py` | 291 | Whole-engagement referential integrity + AP recovery | `test_rockwood.py` |
| `unified.py` | 274 | Tag every verdict cycle × assertion × phase × class into one report | `test_unified.py` |
| `closure.py` | 203 | Deterministic payment→bank→GL reconciliation | `test_closure.py` |
| `acl.py` / `policy.py` | 335 / 157 | ACL `.FIL`/`.layout` reader; Cypress/Metaphor policy seams | `test_acl.py` / `test_policy.py` |
| `engagement_ingest.py` | 418 | Map a client's own CSVs onto canonical AP roles with lineage | `test_engagement_ingest.py` |

**Surfaces, adapters, validation (secondary but active)**
`ledger.py` (658, static shareable HTML) · `studio.py` (593, older detector control
panel + upload) · `validation.py` (400, independent-validation harness) ·
`benchmark.py` (320) + `injections.py` (296) (blind-injection dev benchmark) ·
`modules.py` (315, nine-cycle recompute) · `reconstruct.py`/`apollo.py`/`engagement.py`
(Apollo teaching case) · `head_to_head.py` (161, ACL-equivalent comparison) ·
`run.py`, `acl_baseline.py`, `rockwood_result.py`, `ap_bridge.py` (adapters).

### 2.2 Adjacent capabilities (active, off the single-company spine)

| Package | Files | Role | Test |
|---|---|---|---|
| `noesis/fs/` | 10 | Beneish / Altman forensic screens on **live SEC EDGAR** | `test_fs.py` |
| `noesis/ap/` | 10 | AP recovery (duplicate/split/overbill); ran on real Schmidt data | `test_ap.py` |
| `noesis/mcp/` | 3 | MCP server `noesi-cpa` — 9 tools driving the audit loop for an AI agent | `test_mcp.py` |
| `noesis/seam/verdict.py` | (1 of 17) | **The canonical core** — SeamVerdict envelope + SHA-256 receipt + refusal vocab; imported everywhere | `test_seam.py` |

### 2.3 Dormant / legacy code (present, tested, NOT on the audit product path)

Kept for the research thesis and the falsifiability story; the concrete trim
candidates if the tree is slimmed (see `ARCHITECTURE_MAP.md` §2.4):

| Area | Files | What it is |
|---|---|---|
| `noesis/plugins/` + `host.py` + `scoreboard.py` | 12+2 | The observe→propose→judge→remember "organism" loop; the honesty-gate proof. `test_loop`, `test_scoreboard`, `test_hotswap`. |
| `noesis/aero/` | 7 | DRIFT monitor on turbofan telemetry (synthetic). Adjacent domain. `test_aero.py`. |
| `noesis/seam/*` (minus `verdict.py`) | 16 | The scalar z-score CLASH demo + sibling-repo bridges. Superseded by the audit path; kept as the merged-reconciliation control. |
| `noesis/payloads/strict_judge.py` | 1 | Judge payload for the organism. |

## 3. Static assets (read, not executed)

- **`KOMPOSOS-V-base/`** — 76,500 lines of vendored category-theory math, read-only.
  The system imports **only five modules**: `core.category`, `core.types`,
  `core.gray_coherence`, `categorical.dempster_shafer`, `categorical.quantales`. The
  rest (`oracle/`, `topology/`, `geometry/`, `zfc/`, `cubical/`, `hott/`, `game/`,
  `operadum/`, `cog/`, `domains/`, `bridges/`) is dormant reference — deliberately not
  wired in (see `docs/STRUCTURAL_AUDIT_BOUNDARY.md`).
- **`data/external/audit/acl_sample/`** — the ACL tutorial corpus (Rockwood/Cypress/
  Metaphor). 125 MB. Only `PROVENANCE.md` is tracked; the `.zip` and `extracted/` tree
  are gitignored (real client-format data does not ship in the repo).
- **`seeds/materials.json`** — small seed data for the organism.

## 4. Generated at runtime (`state/`, gitignored)

Nothing here is source; all of it is produced by running the system and is safe to
delete (the engagement will rebuild, though live dispositions/locks live here):

- `engagement_workflow.json` — the **live engagement** (stage decisions, evidence,
  runs, locks). The one file worth preserving between sessions.
- `dispositions.json`, `trail.jsonl` — auditor judgments + the hash-chained trail.
- `*_receipts.jsonl`, `fs_verdicts.json`, `*_benchmark.json`, `*_manifest.json` —
  sealed detector output.
- `*.html` (`engagement_view*.html`, `verdict_ledger.html`, `workpaper_rockwood.html`),
  `evidence_packet_rockwood.json` — rendered reports/exports.
- `evidence/` — content-addressed local store for uploaded evidence files.

## 5. Docs (`docs/` + root)

- **Entry:** `README.md`, `SESSION_HANDOFF.md` (start here), `CLAUDE.md` (agent guide),
  `ARCHITECTURE_MAP.md` (load-bearing vs relic).
- **Canonical:** `docs/MANUAL.md`.
- **Roadmap / product:** `docs/AUDIT_SYSTEM_VALUE_AND_ROADMAP.md`,
  `docs/FUTURE_VALUE_RECOMMENDATIONS.md`.
- **Milestone / protocol:** `docs/FIELD_ENGAGEMENT_INTAKE.md`,
  `docs/NEXT_CODING_AGENT_PROMPT.md`, `docs/INDEPENDENT_VALIDATION.md`,
  `docs/STRUCTURAL_AUDIT_BOUNDARY.md`, `docs/KOMPOSOS_MATH_FOR_AUDIT.md`,
  `docs/INDEPENDENT_TECHNICAL_AUDIT_2026-07-15.md` (dated snapshot), this file.
- **Archived:** `docs/archive/` — the 2026-07-13 planning cluster and pre-audit
  handoff changelogs (historical, superseded).

## 6. Entry-point reference

Runnable with `.\.venv\Scripts\python.exe -m <module>`:

| Command | What it does |
|---|---|
| `noesis.audit.engagement_view --serve [--manifest J]` | The operable engagement UI (127.0.0.1:8790) |
| `noesis.audit.field_intake [--draft F] <manifest>` | Draft / validate a field-engagement manifest |
| `noesis.audit.engagement_ingest …` | Ingestion-only JSON coverage report |
| `noesis.audit.evidence_packet` | Export sealed packet + workpaper |
| `noesis.audit.ledger` / `.studio` / `.ranking` / `.unified` | Static ledger HTML / control panel / ranked queue / unified report |
| `noesis.audit.validation` / `.benchmark` / `.head_to_head` | Independent-validation harness / dev benchmark / ACL comparison |
| `noesis.fs` / `noesis.fs.first_result` | SEC EDGAR forensic screen |
| `noesis.mcp.server` | MCP server (`claude mcp add noesi-cpa -- python -m noesis.mcp.server`) |
| `noesis.host` / `noesis.scoreboard` | The organism loop / falsifiability scoreboard (research) |
| `noesis.aero.first_result` / `.host` | DRIFT monitor (adjacent domain) |
| `noesis.ap.first_result` / `.audit`, `noesis.seam.*` | AP recovery / seam demos |

*Every active detector emits a sealed `SeamVerdict`; refusal is a first-class output;
content hashes are tamper-evident, not signatures. That discipline — not any single
file — is the system.*
