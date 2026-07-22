# aero: the DRIFT monitor (N-CMAPSS-shaped)

AERO is the worked DRIFT instance: actual telemetry is compared with a
flight-condition-aware expectation, persistent residuals produce one warning,
and every warning leaves a receipt.

```text
ncmapss_reader -> healthy_baseline -> drift_judge -> aero.drift receipt
  domain input      expectation        fixed persistence gate
```

The detector sees only W (flight conditions) and X_s (measured sensors).
Health state and RUL are grading metadata; they do not enter the baseline or
drift decision.

## Run

```powershell
python -m noesis.aero.first_result
python -m noesis.aero.host
pytest tests/test_aero.py
```

The first result is a deterministic synthetic mechanism test. It does not use
NASA rows:

```text
proper: detection 1.00; median lead 64 cycles; false alarms 0%
naive:  false alarms 100%
```

The synthetic fixture has four condition channels and fourteen sensor channels
with the N-CMAPSS names, but only one observation per cycle. It reproduces the
important confounder - sensors moving with normal flight conditions - and
locked post-onset wear. Its clean result is screening evidence for the
mechanism, not an N-CMAPSS score.

## Real HDF5 ingestion

Install the optional reader dependency, then select one file and split:

```powershell
pip install -e .[aero]
python -m noesis.aero.host `
  --h5 C:\data\N-CMAPSS_DS02-006.h5 `
  --split dev --aggregation median --n-ref 10 --timeout 600
```

N-CMAPSS records variable-length flights at 1 Hz. The loader in
`ncmapss.py`:

- requires the named W, X_s, A, Y, W_var, X_s_var, and A_var datasets;
- finds unit, cycle, and health state by A_var name rather than hard-coded
  position;
- scans A in bounded chunks instead of materializing the full telemetry file;
- requires each (unit, cycle) group to be contiguous;
- aggregates each flight to one median or mean W/X summary, so persistence and
  lead time remain measured in flight cycles;
- derives end of life from the invariant cycle + RUL label;
- derives observed onset from hs changing from healthy (1) to unhealthy (0);
- keeps onset unknown when a truncated split never observes unhealthy state.

The real-file default uses ten early flight summaries for the baseline instead
of the synthetic fixture's 120. This is a fixed monitor configuration, not a
choice made from the hidden onset label.

## Healthy expectation

`HealthyBaseline` standardizes every flight-condition channel internally
(necessary because altitude is in feet while Mach is near one), fits a
per-engine ridge response using early cycles, and estimates healthy residual
scatter. A Mahalanobis guard refuses conditions outside the reference
envelope. The drift judge then requires five consecutive cycle-level residual
exceedances before warning.

## Honest limits

- No real N-CMAPSS file is bundled here, and the current environment does not
  have h5py installed. The HDF5 contract and chunk grouping are unit-tested
  with arrays/fake datasets, but no federal file result has been produced in
  this workspace.
- A single median/mean summary compresses the within-flight climb/cruise/descent
  trajectory. It preserves cycle units and bounded memory, but may discard
  phase-local fault signatures. A stronger next adapter should compute
  condition-matched residuals at 1 Hz and aggregate the residual health
  indicator once per flight.
- Ten reference flights may be sparse or may contain early abnormal wear in
  some subsets. The monitor never reads hs to select them; real evaluation must
  report contamination sensitivity and refusal rate.
- N-CMAPSS is high-fidelity simulation driven by real flight profiles, not
  measured engine degradation. A measured bearing/battery dataset is still
  needed before making a cross-system claim.
- The monitor warns; it does not prescribe maintenance action.

Primary dataset description: M. Arias Chao et al.,
[Aircraft Engine Run-to-Failure Dataset under Real Flight Conditions for
Prognostics and Diagnostics](https://www.mdpi.com/2306-5729/6/1/5).
