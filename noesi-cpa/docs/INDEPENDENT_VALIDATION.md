# Independent validation protocol (Priority 7)

The in-project blind-injection benchmark (`noesis/audit/benchmark.py`) is honest
regression and ablation evidence, but it is **not** independent: the same project
authored both the cases and the detectors. No field-accuracy claim may rest on it.

This protocol and the harness in `noesis/audit/validation.py` make a genuinely
independent run possible and tamper-evident. The harness cannot *create*
independence — that is a property of people and process — so it enforces the
conditions that make a run count and refuses to green-light a claim otherwise.

## Roles (must be different people/orgs)

- **Detector owner** — freezes the detector and runs the harness. Never authors or
  edits the label manifest.
- **Case designer** — an independent person or organization that designs the hidden
  cases and legitimate controls, or labels real resolved investigations. Never sees
  or tunes to the detector internals.

## Ordering (enforced/recorded)

1. **Freeze the detector.** `detector_fingerprint()` hashes the transitive
   result-producing source surface, including AP and KOMPOSOS dependencies, and
   fails closed if any listed source is missing. Publish that fingerprint to the
   case designer, or have them work fully blind.
2. **Case designer authors a sealed manifest** (see template below) over an
   engagement the detectors have never been tuned on — ideally a *different*
   company, period, schema, and currency than Rockwood. They set `author`,
   `authored_at`, `blind_ack`, and either `detector_fingerprint_ack` (the frozen
   fingerprint they built against) or leave it `"BLIND"`. They run
   `python -m noesis.audit.validation --seal-manifest PATH`, then publish or
   sign the resulting hash through a channel the detector owner cannot rewrite.
3. **Run the harness** with `--detector-author` set to the detector owner. The
   detectors receive only the engagement tables; the manifest reaches only the
   scorer. Detectors never import the manifest.
4. **Score and publish** with the report's confidence intervals and limitations
   intact. Do not drop the limitations block.

## What makes a run count

The report sets `independent: true` only when **all three** hold:

- `manifest.author` differs from `--detector-author`, and
- `manifest.blind_ack` is `true` (the designer attests they did not tune cases to
  detector internals), and
- `detector_fingerprint_ack` is either `"BLIND"` or exactly matches the
  detector fingerprint computed for the run.

`accuracy_claim_allowed: true` additionally requires a **minimum sample floor**
(currently ≥10 anomalies and ≥10 controls). This is a policy gate, not a formal
power analysis and not proof that the cases are representative. Even then, the protocol
requires **replication across multiple engagements** before any published claim —
a single engagement is never sufficient, and the report says so.

## Claim rules

- Never present in-project benchmark numbers (Rockwood injections, Apollo) as field
  accuracy.
- Never publish a metric without its Wilson confidence interval and the report's
  limitations.
- A green `accuracy_claim_allowed` on one engagement means "this run met the
  self-attested independence and minimum-sample gates", not "the tool's field
  accuracy is established".

## What the harness cannot verify

The author name, organizational separation, blind acknowledgement, novelty of the
engagement, and representativeness of the cases are attestations. A self-contained
content hash identifies bytes but does not prove authorship or time of existence;
that requires the case designer to publish or sign the hash independently. These
are reasons for an accountable external reviewer, not properties code can invent.

## Manifest format

Schema `noesis-independent-validation-manifest-v1`. Each condition names the
`tokens` (record identifiers, e.g. a payment or vendor number) whose joint
appearance within one finding counts as detection, its `expected` label (`anomaly` or
`control`), a short `pattern` slug, and a human `description`. Template:
`docs/independent_validation_manifest.template.json`.

Run:

```
python -m noesis.audit.validation --seal-manifest <manifest.json>

python -m noesis.audit.validation \
    --acl <engagement.ACL> \
    --manifest <sealed_manifest.json> \
    --detector-author "<detector owner name/org>" \
    --out state/independent_validation_report.json
```
