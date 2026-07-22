# fs — forensic screens on real public financials

**Point it at a ticker, get a receipted forensic verdict — on free, real SEC
data.** This is the one noesi capability that runs on non-synthetic public data
with no ingestion adapter and no client engagement. It computes two published
forensic models from *as-reported* (pre-restatement) EDGAR XBRL figures and emits
the same tamper-evident `noesis-seam-verdict-v1` receipts as every other monitor.

- **Beneish M-score (1999)** — eight indices comparing year *t* to *t-1*; the
  model was fit on SEC-sanctioned manipulators. `M > -1.78` flags likely earnings
  manipulation.
- **Altman Z'' (book-value variant)** — solvency/distress; `Z < 1.1` is the
  distress zone.

## The honesty discipline

A forensic model is framed here as a **seam between two sources**: management's
*as-reported* statements and an independent statistical benchmark. So:

- A flag is advisory **TENSION**, never CLASH. These models point at a firm for
  scrutiny; they do not convict. noesi refuses to promote a hit into a
  contradiction.
- A missing line item produces an **ORPHAN refusal** — "benchmark not computable,
  alternative procedures required" — never a fabricated score.
- A clean result is **AGREE**, explicitly *"not proof the statements are clean."*

## Run it

```bash
# Live, real data (needs network to data.sec.gov):
python -m noesis.fs --ticker AAPL --fy 2022
python -m noesis.fs --cik 320193 --fy 2022 --no-write

# The falsifiable mechanism scoreboard (offline, illustrative panel):
python -m noesis.fs.first_result
pytest tests/test_fs.py
```

The live CLI resolves the ticker to a CIK via SEC's public ticker map, pulls year
*t* and *t-1*, prints the Beneish and Altman verdicts with their receipt hashes,
and appends the sealed receipts to `state/fs_receipts.jsonl` (use `--no-write` to
skip). Verified live on 2026-07-13: AAPL FY2022 → both AGREE (M -2.197, Z'' 1.86).

## Scoreboard

`first_result.py` grades the Beneish screen on a **labeled illustrative panel**
(`fixtures.py`) — manipulator-profile vs clean-profile firm-years, plus one firm
missing an input so the panel must refuse it:

```
recall (frauds caught): 1.00   specificity: 1.00   precision: 1.00
refused (honesty gate): 1  -- scored neither for nor against
canonical receipts    : valid (5 verdicts sealed)
PASS
```

## Honest boundaries

- **The panel is illustrative, not real filings.** It proves the mechanism
  reproduces the published-threshold behavior with a precision/recall you can
  check — like the AP and audit benchmarks. It is **not** a validated accuracy
  score against a labeled fraud corpus. Building a real panel of SEC-charged
  frauds vs clean peers (live-pulled and frozen) is the next step to a defensible
  field number.
- **EDGAR XBRL reaches back only to ~2009.** Classic pre-XBRL frauds (Enron,
  WorldCom) are not machine-pullable here.
- **Beneish does not catch everything.** It was designed to flag a majority, not
  all, of manipulators; a clean verdict on a later-charged firm (e.g. UAA FY2015
  screens clean here) is expected model behavior, not a bug.
- **Correlation, not proof.** A flag is a reason to look, nothing more. Every
  printed line and every receipt says so.

## Files

| File | Role |
|---|---|
| `edgar.py` | pull as-reported XBRL facts + ticker→CIK resolution |
| `models.py` | `Financials`, `beneish_m`, `altman_z2`, refusal helpers |
| `verdicts.py` | map a screen into the canonical seam envelope |
| `panel.py` / `fixtures.py` | labeled-panel scorer + illustrative cases |
| `first_result.py` | the falsifiable mechanism scoreboard |
| `__main__.py` | the live EDGAR CLI |
| `score.py` | precision/recall/specificity with refusals set aside |
