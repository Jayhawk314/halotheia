# noesi-cpa

**A local-first, honest audit tool.** Ingest a client's books, run full-population
checks, and get back sealed, reproducible findings — with a hard wall between what
the engine *proved*, what it merely *flags for review*, and what it explicitly
**refuses to conclude**. Everything runs on your machine.

> **Naming.** The product/repository is **noesi-cpa**. The Python package is imported
> as **`noesis`** (e.g. `python -m noesis.audit.engagement_view`) — that internal name
> is unchanged and independent of the repository folder's name.

noesi's distinguishing bet is not "more anomaly detection." It is:

1. **Fast structural triage.** It uses the categorical *composition* logic of the
   vendored [KOMPOSOS](KOMPOSOS-V-base/) math to decide, in one linear pass over the
   whole population, whether each accounting composition (`PO → voucher → payment →
   bank → GL`) actually **closes and reconciles** — sorting the population into a
   sealed *cleared* batch and a small *research* queue, instead of an auditor
   reasoning about every record.
2. **Honesty as a first-class feature.** Refusal is a real output ("I cannot check X
   because the data lacks Y"). Findings are typed — proved exception vs. structural
   anomaly vs. missing evidence vs. conjecture — and evidence fusion is *capped* so
   stacking weak signals can never silently become an allegation.
3. **A tamper-evident record.** Every finding is a content-addressed (SHA-256)
   receipt; every human disposition is appended to a hash-chained decision trail that
   detects any later alteration.

> **Honest status.** All accuracy figures in this repo are **development evidence**
> (a reconstructed benchmark and a self-authored blind injection on tutorial data),
> **not field accuracy** — the injections and detectors live in the same project. A
> real accuracy claim needs the independent-validation protocol below, which is built
> but awaits an external case designer and a new engagement. Content hashes make
> receipts tamper-evident; they do **not** authenticate the source document or prove
> authorship. This is a working tool and an honest one — it is not a CPA opinion.

## The audit lifecycle

```
 ingest ──▶ engines ──▶ unified view ──▶ disposition ──▶ conclude ──▶ evidence packet
 client     referential   one report      per finding,     Summary of    portable, self-
 CSVs /     · AP recovery  by audit phase  sealed into a    Audit         sealed workpaper
 ACL        · structural   × cycle ×        tamper-evident  Differences   (receipt v2) for
 corpus       triage +     assertion        hash-chained     vs.          handoff /
              fusion                        trail            materiality   reperformance
            · bank/GL
              closure
```

## Quick start

```bash
# Python 3.12+; from the repo root
pip install -e .            # core deps: uxok (PyPI), numpy
pytest                      # the test suite (206 passing)

# --- run an audit on a client's own CSV exports (columns auto-detected) ---
python -m noesis.audit.engagement_ingest --company Acme \
    --vendors vendors.csv --purchase-orders po.csv \
    --vouchers invoices.csv --payments payments.csv \
    --bank bank.csv --gl gl.csv          # bank/GL optional; refused if absent

# --- operate it: disposition each finding into the tamper-evident trail,
#     with a live Summary of Audit Differences against materiality ---
python -m noesis.audit.engagement_view --serve   # http://127.0.0.1:8790 (local-only)

# --- run a real field engagement from an externally authored manifest ---
#     (authorship, roles, periods, exact SHA-256 per file; see docs/FIELD_ENGAGEMENT_INTAKE.md)
python -m noesis.audit.field_intake --draft ./client_exports --out manifest.json
#     drafts hashes/rows/role guesses; the external preparer completes authorship & extraction
python -m noesis.audit.field_intake manifest.json --out intake_receipt.json
python -m noesis.audit.engagement_view --serve --manifest manifest.json
#     serves ONLY the hash-verified files the manifest names; refuses on any mismatch

# --- export a portable, self-sealed evidence packet + human workpaper ---
python -m noesis.audit.evidence_packet --apollo --materiality 500000 \
    --out packet.json --workpaper workpaper.html

# --- verify the decision trail is intact ---
python -m noesis.audit.trail --file state/trail.jsonl

# --- other surfaces ---
python -m noesis.audit.ledger            # static, shareable verdict-ledger HTML
python -m noesis.audit.studio            # interactive control panel (levers re-run the engine)
pip install -e .[mcp]                    # then drive the whole loop from an AI agent:
python -m noesis.mcp.server              #   claude mcp add noesi-audit -- python -m noesis.mcp.server
```

The always-available demo engagement is **Apollo Shoes** (a reconstructed
nine-cycle casebook — `--apollo` on most commands). The Rockwood ACL corpus is real
client-format tutorial data and is **git-ignored**, so it isn't shipped here.

## The engines

| Module | What it does | Output discipline |
|---|---|---|
| `audit/engagement_ingest.py` | Map a client's own CSVs (any column names) onto the canonical AP roles, with per-file SHA-256, control totals, and row lineage | Unmapped columns / absent keys → **refusal**, never guessed |
| `audit/rockwood.py` | Whole-engagement referential integrity + AP recovery (duplicates, overbills) | Proved exceptions |
| `audit/triage.py` | KOMPOSOS composition closure over the whole population (O(V+E)) → sealed **cleared** batch vs. **research** queue | Cleared batch is sealed; research items carry their structural reason |
| `audit/fusion.py` | Dempster–Shafer fusion of per-entity evidence → belief/plausibility **+ explicit conflict** | Capped at structural anomaly; never a proved exception |
| `audit/closure.py` | Deterministic `payment → bank → GL` reconciliation (clearing, posting, period/cutoff) | Active only with bank/GL data; refuses what it can't test |
| `audit/unified.py` | Tag every verdict `cycle × assertion × phase × class` into one process-shaped report | Overlay only — sealed receipts are never mutated |
| `audit/disposition.py` + `trail.py` | The auditor's judgment per finding, appended to a hash-chained, tamper-evident log | Any alteration is detected and located |
| `audit/evidence_packet.py` | Portable "receipt v2": receipt + lineage + figures + disposition trail, self-sealed, with a human workpaper | States plainly what a hash does and doesn't prove |
| `audit/procedures.py` + `workflow.py` | Versioned procedure contracts compiled into executable/partial/blocked coverage; persistent risk/control/scope/completion decisions, evidence-request lifecycle, team separation-of-duties, immutable run history, sealed workpaper lock | Fail-closed: missing evidence never reads as zero exceptions |
| `audit/field_intake.py` | Validate an externally authored field-engagement manifest (authorship, roles, periods, exact SHA-256s) through the production ingestion path | Refuses repository-authored data as field evidence |
| `fs/` | Beneish / Altman forensic screens on live SEC EDGAR filings | Advisory |

## Independent validation (the accuracy gate)

`audit/validation.py` supplies the machinery for a genuinely independent run — it
cannot manufacture independence, so it **enforces** the conditions:

- freezes and content-hashes the detector source before the run;
- consumes an **externally authored, sealed** label manifest the detectors never
  import;
- marks a run `independent` only when the manifest author differs from the detector
  owner **and** they attest they didn't tune to the detector, and permits an accuracy
  claim only above a minimum sample floor;
- reports precision/recall/specificity with **Wilson confidence intervals** and a
  full limitations block.

Demonstrated refusing a same-author run. See `docs/INDEPENDENT_VALIDATION.md`. A
head-to-head against a fair, hand-written ACL-equivalent AP script lives in
`audit/head_to_head.py` (`python -m noesis.audit.head_to_head`) — honest about where
noesi ties, where it uniquely catches (relational twins, directed cycles), and where
the ACL product is simply more complete.

## Repository layout

```
noesis/audit/     the audit engines, surfaces, and evidence pipeline
noesis/fs/        financial-statement forensic screens (SEC EDGAR)
noesis/{seam,aero,ap,mcp}/  the broader monitor substrate + MCP server
KOMPOSOS-V-base/  vendored KOMPOSOS categorical math (read-only)
tests/            the suite
docs/MANUAL.md    the canonical manual — what each stage does and how to run it
docs/SYSTEM_FOOTPRINT.md  every file, mapped: active code vs static assets
docs/             validation protocol, field-intake guide, roadmap, technical audit
SESSION_HANDOFF.md  start here for the current build state
```

Client data never leaves the machine: the studio and engagement-view servers bind
`127.0.0.1`, the MCP server is stdio, and the only outbound calls are to *public* SEC
EDGAR. External/client data is git-ignored.

## Foundations

The audit tool sits on a small categorical substrate (`noesis/host.py`,
`noesis/seam/`) — an observe → propose → judge → remember loop with a deterministic,
checkable gate and a common `SeamVerdict` receipt envelope shared across domains. The
audit engines emit that same envelope, which is why they compose into one report.
