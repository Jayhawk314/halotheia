# The honesty server — runbook

An MCP server that gives any LLM a deterministic honesty layer: it records what a
session **actually accessed**, then judges every claim the model makes against
that record. A claim about a file never opened is *hollow*; a conclusion built on
an unaccepted premise inherits it; a claim contradicting a committed one is
rejected. The gate never asks another model, and every decision is a
tamper-evident receipt.

**Status: shipped and live.** Registered with Claude Code and reported
`✔ Connected`; driven end-to-end over the real MCP stdio protocol by a real
client (`tests/test_honesty_server_live.py`), reproducing the origin story
QUARANTINE → ACCEPT → REJECT with a persisted, verifying ledger.

## Register

```powershell
pip install mcp
claude mcp add honesty -- python -m halotheia.honesty_server `
    --ledger C:/Users/JAMES/github/halotheia/sessions/honesty.jsonl
claude mcp list        # honesty: ... - ✔ Connected
```

`--ledger` is optional; with it the session ledger is an append-only JSONL file
that survives restarts and is auditable after the fact. Without it the session is
in-memory only.

## The four tools

| tool | what it does |
|---|---|
| `record_access(kind, locator, content="")` | log that the session really accessed something (file read, command run, tool called, URL fetched) — the thing a later claim stands on |
| `assess(text, subject, relation, obj, refers_to, built_on)` | judge a claim's standing → `accept` / `quarantine` / `reject` with receipts |
| `assess_and_commit(...)` | assess, and if accepted record it as durable session truth so a later contradiction is caught |
| `ledger()` | return the hash-chained ledger and whether it verifies |

Each `assess` result carries a plain `standing` line ("grounded…", "not
established…", "conflict…"), the receipts, and the reasons.

## The workflow

Two ways to use it, per the usual inline-vs-advisory split:

- **Advisory (recommended default).** The model calls `record_access` as it works
  and `assess` on its own conclusions before presenting them; ungrounded claims
  are surfaced as *not established* rather than blocked. Near-zero friction — the
  court's overhead is ~130 µs, invisible next to the model's own latency.
- **Inline guardrail.** Wrap a high-stakes action so it only proceeds when the
  belief behind it (`"the payment cleared"`, `"the tests pass"`) assesses to
  `accept`.

## Making access automatic (the strong version — built)

The catch is only as good as the access record. Two levels, both shipped:

1. **Explicit.** The model calls `record_access` for each real action. Simple, and
   enough to catch the origin-story failure — a claim about a file with no
   matching `record_access` is hollow by construction.
2. **Automatic — `--wrap <module>`.** Re-serve a tools module so every call
   *emits an access event by the wrapper itself*, keyed by a natural locator
   (`read_file(path="a.py")` → `file://a.py`, `fetch(url=…)` → `url://…`). The
   model does its work *through* these tools and its later claims ground with no
   cooperation; narration about something never fetched renders hollow.

   ```powershell
   python -m halotheia.honesty_server --wrap examples.sample_tools
   ```

   Verified end to end over real stdio: with `read_file`/`fetch` wrapped, a claim
   about a file goes QUARANTINE → ACCEPT only after the model actually calls
   `read_file`, while a file it never opened stays QUARANTINE — and the model
   never once calls `record_access`. This is the zero-trust deployment: honest by
   construction, not by the model choosing to be. Point `--wrap` at your own
   tools module to cover a real agent's toolset.

## The track record (scorekeeping)

Because every assessment is persisted with its proposer, tags, timestamp, and the
verdict that decided it, the ledger *is* a track record. Aggregate it any time:

```powershell
python -m halotheia.scorekeeping sessions/honesty.jsonl        # human-readable
python -m halotheia.scorekeeping sessions/honesty.jsonl --json  # machine-readable
```

Sample output over a seeded ledger:

```
Honesty track record
  assessments: 5   held up (grounding rate): 40.0%   review rate: 60.0%
  accept 2 / quarantine 2 / reject 1
  by proposer (grounding rate):
    claude                  66.7%  (3 claims)
    rival-llm                0.0%  (2 claims)
  by tag (grounding rate):
    code                    50.0%  (4 claims)
  why claims failed: {'HOLLOW': 2, 'CONFLICT': 1}
```

Pass `proposer` and `tags` to the `assess` tools to get the per-model,
per-domain breakdown — the vendor-neutral "which model holds up, about what,"
measured as standing over time rather than asserted.

A self-contained dashboard (theme-aware, no external requests — opens locally or
publishes as an artifact):

```powershell
python -m halotheia.scorekeeping sessions/honesty.jsonl --html honesty.html
```

## What it guarantees, and what it doesn't

It certifies **standing** — that a real access event backs a claim in this
session — not truth in the world. That is the point: it never ships a false
"verified"; the worst case is an honest "needs review." Truth stays with humans
and evidence.
