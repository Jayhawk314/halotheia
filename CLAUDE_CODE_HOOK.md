# The firewall as a Claude Code hook (plan-native, zero tokens)

Turn the epistemic firewall on inside your own terminal Claude Code sessions. It
makes **no model calls** — it's a deterministic local script that rides on
whatever auth Claude Code already uses (your subscription plan). **No API key, no
credits.**

## What it does

- **PostToolUse on `Read`** → records that Claude actually opened a file.
- **PreToolUse on `Edit`** → **denies** the edit if Claude never read that file this session.
- **PreToolUse on `Write`** → **denies** overwriting an existing file Claude never read (brand-new files are allowed).

This is the origin-story failure caught by construction: an agent editing or
asserting things about a file it never opened. Deny messages are fed back to
Claude, so it self-corrects — reads the file, then the edit goes through.

## Turn it on

Add this to your Claude Code `settings.json` (user-level
`~/.claude/settings.json`, or a project's `.claude/settings.json`). Point the
`command`/`args` at your halotheia checkout:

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
            "args": ["C:/Users/JAMES/github/halotheia/halotheia/claude_code_hook.py"]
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
            "args": ["C:/Users/JAMES/github/halotheia/halotheia/claude_code_hook.py"]
          }
        ]
      }
    ]
  }
}
```

The script self-locates the `halotheia` package (it adds its own repo root to
`sys.path`), so it works even from another project's directory.

## The ledger (this is also your compliance artifact)

State persists across the many separate hook processes of one session via a
hash-chained, tamper-evident JSONL ledger, keyed by Claude Code's `session_id`.
By default it lives under your OS temp dir (`…/halotheia-hooks/<session>.jsonl`).
Point it somewhere durable/auditable with an env var:

```
HALOTHEIA_HOOK_LEDGER_DIR=/path/to/audit/dir
```

That ledger is exactly what `halotheia.compliance.EvidencePackage.from_ledger`
renders into an auditor-ready report — the same evidence the hosted firewall
produces.

## Turn it off

Remove the `hooks` entry from `settings.json`. Nothing else to undo.

## The two audiences, one firewall

| You (plan, terminal) | Businesses (own agents) |
|---|---|
| This hook — rides on your plan, **no API key** | `halotheia.firewall` / `ProofCarryingTools` / the MCP server, with their own API key |

Neither path spends tokens on the firewall itself — the judge is deterministic.
