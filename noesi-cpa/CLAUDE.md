# CLAUDE.md — noesi-cpa

Guidance for Claude Code working in this repository. Start each session by reading
`SESSION_HANDOFF.md`; the canonical manual is `docs/MANUAL.md`.

## What this is

**noesi-cpa** is a local-first, honest audit tool: ingest a client's books, run
full-population checks, and return sealed, reproducible findings with a hard wall
between what the engine *proved*, what it *flags for review*, and what it explicitly
*refuses to conclude*. Every finding is a content-addressed `SeamVerdict`; every
human disposition is appended to a hash-chained decision trail.

## Naming (important)

- The **product / repository** is **noesi-cpa**.
- The **Python package** is imported as **`noesis`** (with the `s`) — e.g.
  `python -m noesis.audit.engagement_view`. This internal name is **unchanged** and
  is independent of the repository folder's name. Do not rename the `noesis/` package.
- Historical docs say "noesi"; that was the prior repo name. `noesis` is the base
  package it has always been.

## Renaming the repository folder — what breaks, what doesn't

Renaming the root folder (e.g. `noesi` → `noesi-cpa`) is **safe for the code**: all
imports target the internal `noesis/` package, and there are no hardcoded folder
paths in the source. Two path-keyed things must be fixed afterward:

1. **Editable install.** The venv's editable finder hardcodes the old absolute path
   to `.../noesis`. After renaming, re-run from the new folder:
   `.\.venv\Scripts\python.exe -m pip install -e .`
   (If imports still misbehave because the moved venv's scripts hold old paths,
   recreate the venv: `python -m venv .venv` then `pip install -e .[mcp]`.)
2. **Claude Code memory / session history** is keyed to the folder path
   (`~/.claude/projects/C--Users-JAMES-github-noesi`). To carry it over, rename that
   project directory to match the new folder
   (`C--Users-JAMES-github-noesi-cpa`) after renaming the repo.

## Running it

Interpreter: `.\.venv\Scripts\python.exe` (Windows). Run tests with
`-m pytest -q --basetemp .pytest_tmp` (the `--basetemp` avoids a Windows tempdir
`PermissionError`). Known-good: **206 passed**.

- Operable engagement UI: `python -m noesis.audit.engagement_view --serve` → http://127.0.0.1:8790
- Field engagement (serves only hash-verified files): add `--manifest <json>`
- Draft a field manifest from a folder of CSVs: `python -m noesis.audit.field_intake --draft <folder>`
- MCP server (needs `pip install -e .[mcp]`): `python -m noesis.mcp.server`,
  register with `claude mcp add noesi-cpa -- python -m noesis.mcp.server`
- Evidence packet / workpaper: `python -m noesis.audit.evidence_packet`

## Working rules

- **Honesty is the product.** Keep the wall between proved exceptions and advisory
  signals; keep refusal a first-class result; content hashes are tamper-evident, not
  signatures. Never present development-benchmark numbers as field accuracy.
- **Don't add KOMPOSOS math families** without a field-observed audit problem that a
  specific tool solves (Ricci / persistent homology are deliberately deferred).
- Keep the worktree committed. Preserve `state/` (gitignored live engagement data).
- The next milestone is the independently authored field pilot — see
  `docs/FIELD_ENGAGEMENT_INTAKE.md`. Do not manufacture "independent" evidence.

## Layout

`noesis/audit/` the audit engines, surfaces and evidence pipeline · `noesis/fs/`
SEC EDGAR forensic screens · `noesis/{seam,ap,aero,mcp}/` verdict core, AP recovery,
DRIFT monitor, MCP server · `KOMPOSOS-V-base/` vendored categorical math (read-only) ·
`docs/` manual, roadmaps, protocols · `docs/archive/` superseded planning docs.

Full file-by-file inventory (active vs static): `docs/SYSTEM_FOOTPRINT.md`.
