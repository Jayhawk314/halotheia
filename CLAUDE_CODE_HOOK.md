# Installing the Firewall as a Claude Code hook

Run the epistemic firewall inside your own terminal Claude Code sessions. It makes
**no model calls** — a deterministic local script that rides on whatever auth
Claude Code already uses (your subscription plan). **No API key, no credits.**

This guide is portable: follow it on any machine with a checkout of this repo.

---

## What it does

- **PostToolUse on `Read`** → records that Claude actually opened a file.
- **PreToolUse on `Edit`** → **denies** the edit if Claude never read that file this session.
- **PreToolUse on `Write`** → **denies** overwriting an existing file Claude never read (brand-new files are allowed).

The deny message is fed back to Claude, so it reads the file first, then proceeds.
It catches one specific, high-cost mistake by construction: editing or overwriting
a file blind. (It is *not* a general hallucination detector — it enforces
grounding, "did you look," not correctness.)

> ⚠️ **Heads-up before you enable it.** This blocks *every* Edit/Write to a file
> not Read in the current session. In normal use Claude reads before editing, so
> it's mostly invisible — but if it gets in your way, the "Turn it off" section is
> one deletion. Consider installing it **per-project first** (see Scope) before
> going global.

---

## Prerequisites

1. **Python 3.10+** on your PATH (`python --version`).
2. A local checkout of this repo. Note its absolute path — call it `<HALOTHEIA>`
   (e.g. `C:/Users/you/github/halotheia` or `/home/you/halotheia`).

The hook script is `<HALOTHEIA>/halotheia/claude_code_hook.py`. It self-locates the
`halotheia` package (adds its own repo root to `sys.path`), so it works from any
working directory — no `pip install` required.

---

## Step 1 — Pick a settings file

| File | Scope |
|---|---|
| `~/.claude/settings.json` | **Global** — every project/session |
| `<project>/.claude/settings.json` | **This project only** (committable for a team) |
| `<project>/.claude/settings.local.json` | This project, personal (gitignored) |

Start with a project file to try it safely; promote to the global file once you're
happy.

## Step 2 — Add the hook (merge, don't overwrite)

Open your chosen settings file and merge in the `hooks` block below, keeping any
existing keys. **Replace `<HALOTHEIA>` with your checkout path** (forward slashes
work on Windows too):

```json
{
  "hooks": {
    "PreToolUse": [
      {
        "matcher": "Edit|Write",
        "hooks": [
          {
            "type": "command",
            "command": "python",
            "args": ["<HALOTHEIA>/halotheia/claude_code_hook.py"],
            "statusMessage": "firewall: checking belief grounding"
          }
        ]
      }
    ],
    "PostToolUse": [
      {
        "matcher": "Read",
        "hooks": [
          {
            "type": "command",
            "command": "python",
            "args": ["<HALOTHEIA>/halotheia/claude_code_hook.py"]
          }
        ]
      }
    ]
  }
}
```

If `python` isn't the right launcher on your system, use `python3`, `py`, or an
absolute interpreter path in `"command"`.

## Step 3 — Activate it

Claude Code only watches settings files that existed when the session started, so
after editing `settings.json` mid-session either:

- open **`/hooks`** once (reloads config), or
- **restart** Claude Code.

New sessions pick it up automatically.

## Step 4 — Verify

Confirm the wired command behaves before trusting it. From a shell, pipe the hook
the JSON Claude Code would send:

```bash
# should print a "deny" decision (file was never read):
echo '{"hook_event_name":"PreToolUse","session_id":"t","tool_name":"Edit","tool_input":{"file_path":"/tmp/x.txt"}}' \
  | python <HALOTHEIA>/halotheia/claude_code_hook.py

# record a read, then the same edit prints nothing (allowed):
echo '{"hook_event_name":"PostToolUse","session_id":"t","tool_name":"Read","tool_input":{"file_path":"/tmp/x.txt"},"tool_response":"hi"}' \
  | python <HALOTHEIA>/halotheia/claude_code_hook.py
echo '{"hook_event_name":"PreToolUse","session_id":"t","tool_name":"Edit","tool_input":{"file_path":"/tmp/x.txt"}}' \
  | python <HALOTHEIA>/halotheia/claude_code_hook.py
```

In a live session, have Claude try to edit a file it hasn't opened — you'll see the
firewall's deny reason.

---

## Turn it off

Delete the `"hooks"` block from the settings file you edited (or toggle it in
`/hooks`). If it still fires in the current session after you remove it, open
`/hooks` or restart — same watcher caveat as activation.

## The ledger (also your compliance artifact)

State persists across the many separate hook processes of one session via a
hash-chained, tamper-evident JSONL ledger, keyed by Claude Code's `session_id`.
Default location: your OS temp dir (`…/halotheia-hooks/<session>.jsonl`). Point it
somewhere durable/auditable with an env var:

```
HALOTHEIA_HOOK_LEDGER_DIR=/path/to/audit/dir
```

`halotheia.compliance.EvidencePackage.from_ledger` renders that ledger into an
auditor-ready control summary with a tamper-evidence attestation.

## Known limits

- **`Grep`/`Glob` don't count as reading** — only `Read` grounds. An edit informed
  only by a grep will be denied (a conservative false stop). Read the file to proceed.
- **File edits only** — it does not gate `Bash` (e.g. "deploy succeeded, run next").
- **Per session** — reads from a previous session don't carry over.

## The bigger firewall

This hook is the cheap, deterministic slice. For programmatic agents (not Claude
Code), `from halotheia.firewall import Firewall` gives the same
AUTHORIZE/HOLD/BLOCK gate as a library, and escalates high-stakes beliefs to the
real COG + ZFC/CAT reasoning engines. See `QUICKSTART.md` and
`PRODUCT_AGENT_FIREWALL.md`.
