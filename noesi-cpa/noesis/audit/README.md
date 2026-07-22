# audit — a reconstructed whole-company evidence benchmark

**Run a set of audit procedures over one engagement, preserve each finding in
the canonical noesis receipt envelope, and grade the demo against a local label
manifest.** Most procedures are CLASH checks: recorded amounts or events are
compared with confirmations, counts, control totals, or rule-based
recomputations. Period-over-period analytics are advisory TENSION signals; they
are not promoted to DRIFT conclusions.

> **What this is, honestly.** This is an audit evidence and exception engine,
> not a CPA opinion. Materiality, evidence sufficiency, sampling, and attestation
> remain professional judgments. The bundled engagement is reconstructed and
> labeled locally; its score is a mechanism test, not field accuracy and not a
> validated score against a licensed Apollo Shoes casebook edition.

## Run it

```bash
python -m noesis.audit
pytest tests/test_audit.py
```

```python
from noesis.audit import build_apollo, run_audit

report = run_audit(build_apollo())
report["answer_key_coverage"]  # 18/18 across exceptions and advisory screening
report["exception_totals"]     # 17/17; precision 1.0; zero exception false positives
report["advisory_coverage"]    # 1/1 seeded signal among 10 review flags
report["verdicts"]             # canonical noesis-seam-verdict-v1 records
```

The compatibility alias `report["totals"]` points to
`answer_key_coverage`; it is not exception-only recall.

## Verified reconstruction result

```
RECOMPUTE EXCEPTIONS  (graded vs local label manifest)
cycle                seeded caught  FP  recall
----------------------------------------------
revenue_ar                5      5   0  1.00
payables                  4      4   0  1.00
inventory                 3      3   0  1.00
payroll                   1      1   0  1.00
fixed_assets              2      2   0  1.00
cash                      1      1   0  1.00
financing                 1      1   0  1.00
----------------------------------------------
TOTAL                    17     17   0  1.00   precision 1.00

Seeded advisory signals surfaced: 1/1 (among 10 review flags)
Answer-key coverage: 18/18
```

There are 18 exception *finding instances* because two sales records support
the same `AR-1` cutoff label. The exception score counts the 17 unique seeded
exception targets. `JE-1` is the eighteenth target, but it is surfaced by an
advisory journal-entry risk screen, not misreported as a recompute exception.

## Procedures

| Cycle | Procedures |
|---|---|
| Revenue / AR | sales cutoff; post-year-end returns; allowance adequacy; prepaid amortization; customer confirmations |
| Inventory | obsolescence; receiving cutoff; physical count vs perpetual records |
| Payables | unrecorded liabilities; AP duplicate/split recovery; control-account tie |
| Payroll | straddling-period accrual recomputation |
| Fixed assets | depreciation recomputation; disposed asset still on register |
| Financing | interest accrual recomputation |
| Cash | bank reconciliation |
| Cross-cutting | trial-balance footing; TB/subledger ties; journal-entry risk flags; analytical review; Benford screening |

## Honesty boundaries

- **Exceptions and advisory risks are separate.** Exceptions affect precision.
  Advisory flags select work for human review and are not called false
  positives merely because a reviewed item is not a known misstatement.
- **Truth labels do not drive detection.** The reconstruction's `_ms` fields
  are copied only after a procedure has selected a record, for grading. A test
  removes every label and verifies that the same findings are still selected.
- **The fiscal year is engagement data.** Date-sensitive procedures use
  `Engagement.fye`; 2014 is only the fixture default.
- **Receipts are content-addressed, not signed.** `run_audit()` returns
  canonical receipt dictionaries. `write_receipts()` writes a deterministic
  JSONL snapshot to `state/audit_receipts.jsonl`, replacing the prior snapshot.
  Do not call that file an immutable or independently witnessed audit trail.
- **Coverage refusal is incomplete.** A confirmation non-reply is correctly
  reported as “alternative procedures required,” but the package does not yet
  have a general schema/coverage gate. Missing required fixture fields may raise
  `KeyError`; they are not silently proven clean.
- **The label manifest needs provenance.** The repository does not include the
  licensed source material or a source-to-label manifest proving that these
  exact 18 labels reproduce a particular Apollo Shoes edition. Treat
  `apollo.py` as local benchmark metadata until that provenance is added.

## Real-data path

`Engagement` holds a trial balance, prior-year trial balance, subledgers, and
an optional answer key. The current procedures expect the field schemas used in
`reconstruct.py`; real books therefore need an explicit ingestion/normalizing
adapter. A defensible real score also needs a separately maintained, blinded
ground-truth set. Running unlabeled books can produce exceptions and receipts,
but cannot produce precision or recall.

To add a procedure, implement
`detector(subledgers, *, fye=...) -> list[finding]`, add it to `DETECTORS`,
and add it to `FYE_DETECTORS` if it is date-sensitive. Existing engines can
also be bridged; `ap_bridge.py` wraps the standalone `noesis.ap` recovery
module.

## Available external sample corpus

The official Armond Dalton ACL sample archive is downloaded locally under
`data/external/audit/acl_sample/`. See its `PROVENANCE.md` for the source
URL, SHA-256, licensing boundary, inventory, and integration order. It is a
publisher tutorial corpus—not real company books—and is not wired into
`run_audit()` yet.

One external-data path already runs through the existing AP engine:

    python -m noesis.ap.audit --file "data\external\audit\acl_sample\extracted\Input Data\Schmidt Cash Disbursements.csv" --vendor VENDOR_NAM --amount CHECK_AMT_ --date DATE1

Last run on 2026-07-13: 735 of 736 payments loaded, one negative reversal was
skipped, amount/date duplicate and split checks ran, and zero candidates were
selected. Invoice, PO, overbill, and receipt checks refused because the source
lacks those fields. A separate advisory first-digit screen returned MAD
0.0208995 (nonconformity). Neither zero candidates nor Benford nonconformity is
a conclusion about fraud.
