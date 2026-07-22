# seam: the CLASH host

SEAM hosts independently implemented consistency checkers in one durable,
event-driven receipt layer. It does not pretend that every domain has the same
definition of agreement.

```text
KOMPOSOS-ENRICH / GRID      --+
KOMPOSOS-SEC native policy  --+--> canonical candidate --> seam ledger --> receipt
KOMPOSOS-IV-CHEM policies   --+
KOMPOSOS-SILICON policies   --+
```

The fixed noesis layer validates the canonical envelope, refuses malformed
records, deduplicates by a content hash, and writes every verdict to JSONL.
The swappable domain policy decides what agreement means:

- GRID uses the authoritative `KOMPOSOS-ENRICH` repository and keeps its
  `GridCoherenceChecker`: plant/BA sections, relative discrepancy, and native
  `GLUE`, `TENSION`, `CONTRADICT` verdicts.
- SEC keeps `GrayCategoryLayer`: structured `TwoCellProxy` pairs and a
  `Modification` carrying `is_coherent`, `gap_type`, and a witness.
- CHEM keeps `run_compatibility_workflow`: its calibrated material-interface
  verdict, component scores, constraint vetoes, and ensemble evidence. It also
  emits the workflow's native Gray strategy-coherence result as a separate
  receipt, because "these materials conflict" and "these reasoning paths
  conflict" are different claims.
- SILICON keeps three policies: multi-view H0/H1 fidelity coherence with its
  specificity-weighted trust gate; double-patterning two-colorability with BFS
  and signless-Laplacian corroboration; and semiconductor interface verdicts
  behind physics, COG, and HonestyGate.
- The local scalar `ClashChecker` is retained only as a synthetic mechanism
  test. It is not the policy used for any sibling repository.

The sibling repositories expose overlapping top-level packages such as `core`.
Loading them together would make imports order-dependent, so each native check
runs in an isolated child interpreter. No files in either sibling repo are
changed.

## Run

Use the Python 3.12 environment containing uxok:

```powershell
python -m noesis.seam.first_result
python -m noesis.seam.repository_result
python -m noesis.seam.production_result
python -m noesis.seam.host --domain grid
python -m noesis.seam.host --domain grid --mode pipeline_fixture
python -m noesis.seam.host --domain sec
python -m noesis.seam.host --domain sec --mode path --target C:\code\target.py
python -m noesis.seam.host --domain chem
python -m noesis.seam.host --domain chem --mode pair --material-a NMC811 --material-b Li3PS4 --material-domain battery
python -m noesis.seam.host --domain silicon
pytest
```

Override discovery when the sibling folders have different names:

```powershell
$env:KOMPOSOS_ENRICH_ROOT = "C:\path\to\KOMPOSOS-ENRICH"
# Legacy override remains accepted:
$env:KOMPOSOS_GRID_ROOT = "C:\path\to\older-KOMPOSOS-GRID"
$env:KOMPOSOS_SEC_ROOT = "C:\path\to\KOMPOSOS-SEC"
$env:KOMPOSOS_CHEM_ROOT = "C:\path\to\KOMPOSOS-IV-CHEM"
$env:KOMPOSOS_SILICON_ROOT = "C:\path\to\KOMPOSOS-SILICON"
```

The host appends canonical records to `state/seam_receipts.jsonl`. Each record
contains the domain key, native policy identifier, source identities, score,
reason, evidence, tick, and a SHA-256 content receipt.

`KOMPOSOS-ENRICH` is now the default GRID root. The adapter-owned coherence,
crosswalk, sheaf-audit, eGRID, EIA-923, and synthetic-source files were
hash-compared with the older `KOMPOSOS-GRID` checkout and are byte-identical,
so existing GRID fixture and pipeline results do not change. The correction is
about repository authority and access to ENRICH's broader grid work.

For real plant-level federal workbooks, install the GRID input dependencies and
point the host at both native sources:

```powershell
pip install -e .[grid]
python -m noesis.seam.host --domain grid --mode files `
  --egrid C:\data\egrid2023_data_rev2.xlsx `
  --eia923 C:\data\EIA923_2023.xlsx `
  --year 2023 --tolerance 0.02 --timeout 600
```

Files mode loads each workbook exactly once, runs the native level-0 plant
check, optionally discovers and receipts accepted facility crosswalks, reruns
coherence at level 1 when a quotient was found, and emits the native global
sheaf audit. Use `--no-crosswalk` or `--no-sheaf` only when intentionally
isolating a stage. Missing files, malformed options, and absent loader
dependencies fail explicitly through `seam.adapter_error`.

SEC path mode calls the native `MythosRace.scan_path()` on one file or
directory and receipts every returned `VulnerabilityCandidate` with its Gray
proof, gap type, severity, location, MITRE mapping, chainability, and
remediation:

```powershell
python -m noesis.seam.host --domain sec --mode path `
  --target C:\code\service --timeout 600
```

The native scanner returns gaps only. A scan with zero findings therefore
emits zero item-level verdicts; noesis does not turn absence of a finding into
an `AGREE` claim. Adapter and configuration failures are canonical `ERROR`
receipts before the stream closes, so failed observation cannot disappear from
the audit trail.

CHEM pair mode calls the repository's shared compatibility service directly,
including its domain bridge, typed-morphism adjustment, isotonic calibration,
ZFC constraint summary, ensemble, optional MD result, and Gray strategy
coherence:

```powershell
python -m noesis.seam.host --domain chem --mode pair `
  --material-a NMC811 --material-b Li3PS4 `
  --material-domain battery --temperature-c 25
```

One pair produces two receipts:

- `interface`: `AGREE` when the native workflow says the materials are
  viable and `CLASH` when it says they are non-viable.
- `reasoning_coherence`: the native ensemble's Gray coherence result,
  independently receipted as `AGREE`, `CLASH`, or `AMBIGUOUS` if it was
  not checked.

There is an important honesty boundary. In this compatibility workflow,
`run_zfc_summary` converts the same domain bridge's `score_all` outputs into
logical constraints. Those constraints can expose vetoes and proof structure,
but they are not an independent measurement or laboratory replication. Noesis
records that input contract on every CHEM interface receipt and does not invent
an `ORPHAN`/`HOLLOW` dual-engine verdict that the native workflow did not
return.

SILICON exposes three native modes beyond its locked fixture:

```powershell
# Three supplied EDA views of one design
python -m noesis.seam.host --domain silicon --mode fidelity_files `
  --verilog C:\design\final.v --def C:\design\final.def `
  --spef C:\design\final.spef --lef C:\pdk\cells.lef

# Double-patterning decomposability on one GDS layer
python -m noesis.seam.host --domain silicon --mode dp_gds `
  --gds C:\design\final.gds --layer 13 --distance 700

# Semiconductor interface policy
python -m noesis.seam.host --domain silicon --mode material_pair `
  --material-a GaN --material-b GaAs `
  --context GaN --context AlGaN --context GaAs --context Si
```

The mappings preserve SILICON's refusal boundary:

- The global fidelity nerve is `AGREE` only when native H0=1 and H1=0.
  A native obstruction is `CLASH`. Per-net `TRUSTED` divergences are
  `CLASH`; `UNCORROBORATED` or `HOLLOW` findings are `AMBIGUOUS`.
- A two-colorable layer is `AGREE`; a native odd-cycle conflict is `CLASH`.
  Corroborated conflict components and their localized support receive separate
  receipts; uncorroborated regions stay `AMBIGUOUS`.
- A semiconductor `AGREE` remains `AGREE`, a physics `REJECT` becomes a
  material-seam `CLASH`, and `HOLLOW` becomes `AMBIGUOUS` because it is
  an evidence failure, not proof of physical incompatibility.

Supplied Verilog/DEF/SPEF files are marked `unverified_artifact`: this adapter
does not validate SILICON's receipt-manifest hashes. GDS conflict results remain
`structural_only`, not foundry-measured edge-placement error. SILICON's
reliability/hotspot reports are intentionally not sent through AERO's DRIFT
tracker: they are static or counterfactual design risk, not observed degradation
over time.

## What is proved now

`repository_result` executes the repositories' actual checker classes on their
own explicit fixtures:

- GRID: the native synthetic plant fixture, including planted contradictions.
  Noesis also records source-coverage gaps as `ORPHAN`; the native overlap-only
  report otherwise treats disjoint coverage as vacuously coherent.
- SEC: the native Gray checker on one coherent pair and three explicit gap
  classes (privilege, lifetime, and missing synchronization).
- CHEM: the native compatibility workflow for NMC811+LLZO and
  NMC811+Li3PS4. The first produces compatible interface/coherent-reasoning
  receipts; the second produces a calibrated non-viable interface with an
  electrochemical-stability veto and a separate six-gap Gray-coherence clash.
- SILICON: native clean/cyclic fidelity fixtures, path/triangle
  double-patterning fixtures, and GaN/AlGaN versus GaN/GaAs material verdicts.
  The locked contract yields 3 AGREE, 4 CLASH, and 3 honest AMBIGUOUS records;
  all planted global conflicts are recovered without promoting the
  uncorroborated per-net findings.

`--mode pipeline_fixture` runs GRID's crosswalk and sheaf stages as well. On
the locked fixture it accepts one native facility quotient and reports a global
obstruction; this exercises the production stage wiring without claiming the
fixture is federal data.

`production_result` combines that full GRID fixture pipeline, an actual SEC
path scan against `tests/fixtures/sec_scan_target.py`, a direct CHEM pair,
and SILICON's local ORFS artifacts when present. On the current receipt bundle,
SILICON reports a globally coherent three-view nerve (H0=1, H1=0) alongside 25
trusted localized view-coverage divergences, plus 19 native layer-13
double-patterning conflicts in 14 trusted regions. The adapter deliberately
marks those EDA inputs unverified until it validates the manifest hashes.

This proves protocol compatibility and durable hosting. Real GRID files,
explicit SEC scan targets, SILICON EDA artifacts, and configured material pairs
are accepted. No federal workbooks are bundled here, the SEC path bridge is a
one-shot `MythosRace` scan rather than the periodic
`GrayCoherenceRuntime`, and no SILICON result is promoted to foundry signoff.

## Next adapters

The production GRID adapter now consumes the same native stages directly from
workbooks. A future repository-side JSON export would reduce coupling to its
internal dataclasses. For continuous SEC operation, schedule
`GrayCoherenceRuntime.scan_now()` and consume `ScanResult.report.findings`.
The current path adapter already establishes the canonical finding shape; the
ledger and receipt schema do not change. For CHEM, the next falsifiable result
is a frozen, de-duplicated blind compatibility set or external experimental
interface dataset. Its current curated pair proves the adapter contract, not
new predictive accuracy. For SILICON, the next receipt-layer upgrade is to
validate supplied files against `docs/receipts_manifest.json` before allowing
its native `measured` tier; the current adapter fails honestly to
`unverified_artifact`.

## ENRICH nuclear boundary

ENRICH also contains `domains/nuclear`, but it is not yet a noesis production
domain. The checked-in nuclear inputs are a six-node hard-coded 2026 baseline
and two editable CSV templates. They are useful mechanism/scenario fixtures,
not an independently sourced enrichment dataset.

The current executable output also does not match the older committed report:
the live geometry path returned edge curvatures 0.50/0.75, while
`reports/comprehensive_nuclear_analysis.md` records 0.25/0.50. The live
`tool_bottlenecks` policy classifies the 0.50 edges as `STABLE`, while the
action-portfolio code uses different thresholds. In addition, the sibling's
focused nuclear pytest target currently fails during package collection even
though direct module calls execute.

Noesis therefore does not publish those scenario assumptions as nuclear
`CLASH` or `DRIFT` receipts. Before adding the domain, ENRICH needs one
canonical result object, cited/versioned civilian supply-chain inputs, one
bottleneck threshold policy, regenerated reports, and a falsifiable control.
Operational enrichment or centrifuge-design detail is outside this adapter's
scope.
