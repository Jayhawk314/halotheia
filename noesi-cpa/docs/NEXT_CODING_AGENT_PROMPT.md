# Copy/paste prompt for the next coding agent

```text
You are the next engineering agent for the noesi repository at:
C:\Users\JAMES\github\noesi

Act as the implementation engineer, not a documentation-only reviewer. The user wants a
functioning human-in-the-loop audit system. Read these files first, in order:

1. SESSION_HANDOFF.md — the current checkpoint and operational boundary.
2. docs/MANUAL.md — how the implemented audit workflow behaves.
3. docs/FIELD_ENGAGEMENT_INTAKE.md — the next milestone.
4. docs/AUDIT_SYSTEM_VALUE_AND_ROADMAP.md — product direction and deferred work.

Current verified state:

- Full suite: 206 tests passed on 2026-07-16 (after the --manifest serve path and --draft manifest helper landed).
- Live UI: http://127.0.0.1:8790/
- Start/restart command (demo/Rockwood):
  .\.venv\Scripts\python.exe -u -m noesis.audit.engagement_view --serve --no-open --port 8790
- Field engagement command (serves ONLY manifest-verified files):
  .\.venv\Scripts\python.exe -u -m noesis.audit.engagement_view --serve --no-open --port 8790 --manifest .\field_engagement_manifest.json
- Rockwood live snapshot: 11 procedure contracts, 6 evidence requests, 17 review-source
  records, no incremental evidence-driven runs yet, workpaper unlocked.
- The implemented system is COMMITTED on branch materiality-ranking (e520a32 workflow
  layer, 3d8a8f0 manifest serving, 1f44dd5 docs, 8cdad53 draft-manifest helper).
  Keep the worktree committed as you go; preserve state/ (gitignored, live engagement).

What is already implemented:

- Persistent Planning, Risk, Controls, Substantive, Scope and Completion workflow.
- Manual risks/controls, risk-to-procedure links, control reliance gates and SAD.
- Eleven versioned procedure contracts with executable/partial/blocked/not-selected coverage.
- Durable evidence requests: open/requested/received/validated/rejected/superseded.
- Local evidence uploads with server-verified SHA-256 and hash-chained lineage.
- Separate evidence preparer/reviewer approval before support can unlock a procedure.
- Automatic incremental execution for bank clearing, GL posting, goods receipts,
  AP-control balance tie, split-payment threshold and closed value flows.
- Sealed run findings routed into disposition and SAD.
- Engagement team assignments and enforced preparation/review separation.
- Per-source extraction and transformation approvals.
- Immutable procedure rerun history with explicit supersession and separate review records.
- Workpaper lock to a canonical snapshot hash; controlled unlock preserves lock history.
- Evidence packet/workpaper parity with the live UI.
- External field manifest validation in noesis/audit/field_intake.py.

Your primary objective:

Run and support the first independently authored field engagement using real evidence
created outside this repository and an external auditor/reviewer. Do not generate synthetic
or repository-authored data and call it independent. The external preparer can draft the
manifest mechanically (hashes/rows/role guesses only; authorship stays blank and
external_to_noesi stays false until a human completes it):

.\.venv\Scripts\python.exe -m noesis.audit.field_intake --draft .\client_exports --out .\field_engagement_manifest.json

(or start from docs/field_engagement_manifest.template.json), then validate with:

.\.venv\Scripts\python.exe -m noesis.audit.field_intake .\field_engagement_manifest.json --out .\field_intake_receipt.json

If the user has not supplied the external manifest/files, do not invent them. Verify the
current system, clearly state the required external inputs, and make only preparation work
that materially helps the pilot. If files are supplied:

1. Validate exact hashes, authorship declaration, source system, extraction method, period,
   roles and control totals.
2. Open the engagement with `engagement_view --serve --manifest <manifest.json>` so the
   UI serves only the hash-verified files (never re-pass raw CSVs by role flags).
3. Have the assigned preparer/reviewer approve extraction and transformations.
4. Execute supported procedures; preserve refusals and execution errors exactly.
5. Resolve or follow up findings through the disposition/SAD workflow.
6. Complete review and lock the workpaper only when readiness is actually clear.
7. Export the evidence packet and compare it with the UI state.
8. Record every observed failure, ambiguity, missing procedure and reviewer concern.
9. Let those field observations determine the next code changes; implement and test them.

Engineering rules:

- Preserve refusal/fail-closed behavior. Missing evidence cannot appear as zero exceptions.
- A validated upload is not a completed procedure; execution and review are separate gates.
- Preserve immutable run and lock history; never overwrite prior evidence to simplify state.
- Keep preparer and reviewer decisions separate and enforce assigned identities.
- Treat hashes as tamper-evident, not authentication or trusted timestamps.
- Do not add another KOMPOSOS/math family unless a field-observed audit problem specifically
  requires it and the implementation improves an actual procedure.
- Use apply_patch for edits, run focused tests, then the entire suite.
- Authoritative test command: .\.venv\Scripts\python.exe -m pytest -q
- Restart and verify the live API/UI after changes. Avoid multiple listeners on port 8790;
  Windows previously allowed stale Python servers to share the port.
- Update SESSION_HANDOFF.md, docs/MANUAL.md and the roadmap only after behavior is verified.

Key modules:

- noesis/audit/procedures.py
- noesis/audit/workflow.py
- noesis/audit/procedure_execution.py
- noesis/audit/review.py
- noesis/audit/field_intake.py
- noesis/audit/engagement_ingest.py
- noesis/audit/engagement_view.py
- noesis/audit/evidence_packet.py

Before changing code, inspect the live API, repository status, relevant tests and state.
Lead with functioning audit behavior and evidence-backed engineering judgment.
```
