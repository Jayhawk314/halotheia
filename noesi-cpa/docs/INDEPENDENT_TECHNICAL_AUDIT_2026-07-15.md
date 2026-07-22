# Independent technical audit — validation harness (2026-07-15)

## Scope and role

This is a **technical / code review** of the Priority 7 independent-validation
harness (`noesis/audit/validation.py`) and its tests and docs. The reviewer acted
as an independent code auditor of the mechanism, **not** as a blind external case
designer. No externally authored manifest and no new engagement were supplied.

**Therefore this document is not, and must not be cited as, independent field-accuracy
validation of the noesi detectors.** It certifies only that the harness enforces its
stated gates and reports honestly.

## What was reviewed

- `noesis/audit/validation.py` (fingerprint, manifest validation/sealing, scoring,
  gating, CLI).
- `tests/test_validation.py` (9 tests).
- `noesis/audit/benchmark.py` (triage/fusion ablation integration).
- `docs/INDEPENDENT_VALIDATION.md`, `docs/independent_validation_manifest.template.json`.

## Verification performed

- **Full suite: 137 passed** (exit 0, ~169 s), run with
  `-m pytest -q --basetemp .pytest_tmp_full_final`. On Windows the default pytest
  temp directory raised `PermissionError`; a workspace `--basetemp` resolves it. The
  suite is **slow, not hanging**: `--durations` shows the cost is spread across
  `test_mcp.py` (≈23 s / 16 s / 15 s), `test_studio.py::test_materiality_lever…`
  (≈15 s), `test_benchmark.py` (≈13 s, now runs triage+fusion twice), and
  `test_rockwood.py` / `test_ledger.py` (≈7–8 s). No single test hangs. The large
  warning count (~500k) is the KOMPOSOS sqlite datetime `DeprecationWarning` emitted
  each time an in-memory `Category` is built.
- **Fingerprint completeness:** all 19 listed sources exist; `detector_fingerprint()`
  returns `source_count = 19` with no `MISSING`, and fails closed
  (`FileNotFoundError`) if any listed source is absent (verified by
  `test_detector_fingerprint_fails_closed_on_missing_sources`).
- **End-to-end on real Rockwood (same author):** the current harness returns
  `NOT_INDEPENDENT_SAME_AUTHOR`, `independent=false`, `accuracy_claim_allowed=false`,
  with the corrected 19-source fingerprint and the new fields. Saved as a clearly
  labelled non-independent demo (`state/validation_same_author_demo.json`).

## Findings verified (qualified positive opinion)

The following corrections are present and behave as intended:

1. **Fingerprint hardening.** The frozen surface now covers 19 transitive
   result-producing sources, including AP (`noesis/ap/checks.py`, `model.py`,
   `verdicts.py`) and the two KOMPOSOS algorithms actually used
   (`core/category.py`, `categorical/dempster_shafer.py`, plus their runtime deps).
   The prior nonexistent `noesis/ap/duplicates.py` / `overbills.py` entries are gone.
2. **Fail-closed fingerprinting.** A missing listed source raises rather than
   silently recording `"MISSING"` — the earlier failure mode that produced the now
   superseded report.
3. **Strict manifest validation** (`_validated_manifest`): required fields incl.
   `manifest_hash`; non-empty `author`/`engagement`; ISO-8601 `authored_at`; strict
   JSON-boolean `blind_ack` (a string `"false"` is rejected); `detector_fingerprint_ack`
   is `"BLIND"` or a 64-hex SHA-256; non-empty, **unique** condition ids; non-empty
   string tokens; and a content hash that must match.
4. **Fingerprint-acknowledgement gate.** A non-`BLIND` ack that does not match the
   current fingerprint yields `NOT_INDEPENDENT_FINGERPRINT_MISMATCH`
   (`test_stale_detector_fingerprint_is_not_independent`).
5. **Token co-occurrence.** `_score` credits a condition only when all its tokens
   appear **within one serialized finding**; tokens scattered across unrelated
   findings no longer earn credit (`test_condition_tokens_must_cooccur_in_one_finding`).
6. **Honest statistics.** Wilson score intervals are reported for precision, recall,
   and specificity. At the demo's n=3 the recall interval is (0.44, 1.0) — correctly
   wide, i.e. a small sample proves little.
7. **Honest status vocabulary.** The misleading "adequately powered" wording was
   replaced with `minimum_sample_met` and statuses `INDEPENDENT_BELOW_MINIMUM_SAMPLE`
   / `INDEPENDENT_MINIMUM_SAMPLE_MET`; docs state this is a policy floor, not a power
   analysis.
8. **Self-attestation disclosure.** The report's limitations state that author
   identity, organizational separation, and blind status are self-attested, and that
   an embedded hash proves content identity only if the designer publishes/signs it
   through an independent channel.
9. **Sealing workflow.** `seal_manifest()` and the `--seal-manifest` CLI let the case
   designer compute the hash; the raw template is not directly loadable until sealed.

No functional defect was found in the reviewed code.

## Residual limitations (the real gate — unchanged by this review)

These are people/process properties the harness cannot supply, and they remain open:

- **No separate accountable case designer.** All cases to date are self-authored.
- **No externally created sealed manifest.** No manifest has been authored outside
  the detector project.
- **No new engagement.** All evidence is on Rockwood; there is no different
  company/period/schema/currency.
- **No representative sampling and no cross-engagement replication.**
- **Hash ≠ provenance.** A self-contained content hash proves bytes, not authorship
  or time of existence, unless independently published or signed.
- **Detection ≠ acceptance.** Token co-occurrence in a finding is not an auditor
  accepting the finding, nor a confirmed-dollar / investigator-minute outcome.

## Conclusion

The harness is technically sound and enforces its gates: on every run performed it
reports `independent=false` and `accuracy_claim_allowed=false`, and it refuses to
bless its own cases. **No independent accuracy claim is made or permitted at this
time.** A field-accuracy claim requires all of: a genuinely separate accountable case
designer, a sealed manifest created outside the detector project, a new engagement,
adequate representative sampling, and replication across engagements.

The prior `state/independent_validation_report.json` (incomplete fingerprint, missing
fields) has been preserved as
`state/independent_validation_report.SUPERSEDED-2026-07-15.json` and is not to be
cited as current; see `state/independent_validation_README.md`.
