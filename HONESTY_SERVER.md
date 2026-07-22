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

## Making access automatic (the strong version)

The catch is only as good as the access record. Two levels:

1. **Explicit (works today).** The model calls `record_access` for each real
   action. Simple, and enough to catch the origin-story failure — a claim about a
   file with no matching `record_access` is hollow by construction.
2. **Automatic (the productization step).** Wrap the harness's real tools (Read,
   Bash, Fetch…) so every tool call *emits an access event by the wrapper itself*
   — then narration about a tool that was never called renders hollow with no
   cooperation from the model. aletheia's MCP server already demonstrates this
   pattern with `--wrap <module>`; porting that wrapper is the next increment for
   a zero-trust deployment.

## What it guarantees, and what it doesn't

It certifies **standing** — that a real access event backs a claim in this
session — not truth in the world. That is the point: it never ships a false
"verified"; the worst case is an honest "needs review." Truth stays with humans
and evidence.
