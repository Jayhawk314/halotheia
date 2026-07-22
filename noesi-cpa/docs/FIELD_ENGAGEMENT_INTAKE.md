# Independent field-engagement intake

The field pilot must use accounting exports and supporting evidence authored outside
the noesi repository and outside its synthetic/demo generators. This is a provenance
boundary, not a marketing label.

1. Draft the manifest mechanically from the folder of exports — this computes each
   file's SHA-256, row count and a canonical-role guess, and nothing else:

```powershell
.\.venv\Scripts\python.exe -m noesis.audit.field_intake --draft .\client_exports --out .\field_engagement_manifest.json
```

   (Or copy `docs/field_engagement_manifest.template.json` by hand.) The draft is
   deliberately invalid until completed: `external_to_noesi` starts `false` and every
   authorship/extraction claim is blank, because those are claims about how the
   evidence was obtained — the tool cannot supply them.
2. Fill in the entity, period, external preparer/organization and authorship declaration;
   confirm every role guess.
3. Record each file's source system, extraction method, covered period and control total
   **taken from the source system, not summed from the CSV**. Do not edit the files
   after hashing.
4. Validate before opening the engagement:

```powershell
.\.venv\Scripts\python.exe -m noesis.audit.field_intake .\field_engagement_manifest.json --out .\field_intake_receipt.json
```

The validator refuses missing files, incorrect hashes, unknown/duplicate roles, missing
period/extraction metadata, or evidence not declared external to noesi. Successful
validation maps each CSV through the production canonical ingestion and reports every
mapped/unmapped field, row count and control total.

5. Open the engagement UI **from the manifest itself** — never by re-passing raw CSVs:

```powershell
.\.venv\Scripts\python.exe -u -m noesis.audit.engagement_view --serve --no-open --port 8790 --manifest .\field_engagement_manifest.json
```

`--manifest` re-runs the full validation at serve time and serves exactly the
hash-verified files; any mismatch refuses to start. The intake receipt (authorship,
verified hashes, ingestion lineage) is carried into the workflow view, the review
register, and the sealed evidence packet, so provenance travels with the engagement.

The external auditor should then inspect the intake receipt, approve extraction and
transformations in the engagement UI, perform/review the procedures, resolve findings,
and lock the ready workpaper. Unlocking creates a superseding snapshot; it never rewrites
the prior lock record.
