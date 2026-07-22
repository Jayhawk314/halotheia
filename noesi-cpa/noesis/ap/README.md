# ap — forensic accounts-payable recovery (a CLASH monitor)

**Find the money that leaked past the ERP's own controls, with a receipt for
every dollar.** A worked instance of the noesis CLASH pattern pointed at
AP-recovery auditing: read a payment register, surface duplicates, structured
(split) payments, overbills, and unsupported spend — and prove it against a
falsifiable control.

## Run it

```bash
python -m noesis.ap.first_result   # the falsifiable benchmark (expect PASS)
pytest tests/test_ap.py            # the tests
```

## The result (synthetic register with injected leaks)

```
precision / recall / F1 : 0.99 / 1.00 / 0.99
dollars recovered       : $758,245 of $758,245 at risk
naive ERP control       : $56,333  (recall 0.19)
```

The ERP's own controls (exact-invoice block + totals reconciliation) recover
$56k; the seam-aware pass recovers $758k. The **$702k gap is the recovery case**
— money a netted subledger hides because a duplicate sits in *both* sides and the
totals still tie.

## Why the control fails (the whole point)

This is the SEAM thesis in accounting: **the merged/netted view hides the
disagreement.** An exact-string duplicate block is defeated by reformatting
(`INV-0045` vs `inv 45`); a totals reconciliation is defeated by any error that
nets out. The honest control here is exactly what an ERP already does, so the gap
is real recoverable dollars, not a strawman.

## What it detects

| Finding | Seam | Canonical verdict |
|---|---|---|
| `DUPLICATE` | same vendor + **canonical** invoice + amount, paid twice | CLASH |
| `SPLIT` | same vendor/day, sub-threshold pieces summing over the approval limit | CLASH |
| `OVERBILL` | invoice paid above its PO | CLASH |
| `NO_PO` | high-value spend with no purchase order | ORPHAN |
| `NO_RECEIPT` | paid with no goods receipt | ORPHAN |

The honest engine behind duplicates is `canonical_invoice`: it normalizes case,
separators, and leading zeros so reformatted duplicates collapse to one identity
— while a genuinely different invoice number stays distinct. Real duplicates hide
behind formatting; coincidences do not.

Every finding maps to the canonical, content-addressed `SeamVerdict`
(`noesis/ap/verdicts.py`), so AP is receipted and deduplicated by the same fixed
layer as the GRID/SEC/CHEM/SILICON bridges — a CLASH (records that cannot all be
true) or an ORPHAN (a payment with no counterpart to compare against).

## Honest limits

- Real AP data is confidential; this proves the **mechanism** on a synthetic
  register with locked injected leaks, not field accuracy. The next step is the
  same detectors over **public government vendor payments** (USAspending / state
  comptroller open data) for a real duplicate/split scoreboard.
- `SPLIT` is a review-candidate detector (~0.9 precision by design): structuring
  and a busy vendor's legitimate same-day invoices can look alike. It flags for a
  human, it does not conclude — the monitor says *what*, the auditor decides.
- Detection is only as good as the register's fields; missing PO/receipt data
  becomes ORPHAN (investigate), never a fabricated AGREE.
