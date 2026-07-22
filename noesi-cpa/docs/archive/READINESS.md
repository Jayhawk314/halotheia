# noesi — readiness: accessible, secure, human-in-the-loop, general

> **Archived 2026-07-17.** This 2026-07-13 four-track plan largely came true: the
> human-in-the-loop workflow, client-CSV/field ingestion, and local-first security
> posture described here as "now/next" are built and committed. Retained as the
> original readiness plan. Current state: `SESSION_HANDOFF.md`, `docs/MANUAL.md`,
> and `docs/AUDIT_SYSTEM_VALUE_AND_ROADMAP.md`.

*Written 2026-07-13. The plan to go from "a working engine" to "a tool an agency
can run on real client data." Companion to `VALUE_AND_ROADMAP.md` (market) and
`../../ARCHITECTURE_MAP.md` (code).*

Four tracks. Each says what is **done**, what ships **now** (this build), and what
is **next**. Underneath all of them: one **validated engagement** (labeled or
blind-injected books) is the credibility keystone — until it exists, every score
is "mechanism works," not "field accuracy."

---

## Track 1 — General: run on *any* client's books

- **Done.** GL/CSV ingestion (`noesis/audit/gl.py`): detects messy real columns,
  normalizes debit/credit or signed amounts, and reports coverage/refusal instead
  of crashing. Plus the whole ACL corpus path.
- **Now.** Wire an ingested client GL file into the operable surfaces — the
  ledger, the studio, and the MCP tools — as a selectable **engagement**, so the
  full loop (set materiality → run → review → dispose → conclude) points at real
  books, not just the demo corpus.
- **Next.** Subledgers/aging ingestion; Excel + common ERP exports; then the
  document-extraction layer (leases/contracts) — built via the agent path, where
  an LLM proposes structured values that the deterministic engine checks and
  seals. Adopt an evidential-object schema (value + source pinpoint + hash) then.

## Track 2 — Secure: protect client data

**Principle: local-first.** Client data never leaves the machine — the studio
binds to `127.0.0.1`, the MCP server is stdio, and the only outbound calls are to
*public* SEC EDGAR. "Your books never leave your laptop" is a real advantage over
cloud audit SaaS. Guard it deliberately.

- **Done.** External/client data is gitignored; the studio is loopback-only.
- **Now.** A **tamper-evident audit trail**: every human disposition is appended
  to a hash-chained, append-only log (`noesis/audit/trail.py`), so the record of
  *who decided what* can be verified and any alteration/insertion/deletion is
  detected. This closes the documented "receipts are not append-only" gap for the
  decisions that matter most — the auditor's judgments.
- **Next.** Sign the trail (per-engagement key); encrypt engagement data at rest;
  PII redaction when raw records are surfaced; access control if ever networked;
  and a hard rule: **no client data to any cloud model** without a
  data-processing agreement / no-training guarantee — or use a local model.

## Track 3 — Human-in-the-loop: the auditor decides, the agent proposes

- **Done.** The disposition workflow — a human dispositions every finding, and
  the Summary of Audit Differences concludes against materiality. The MCP agent
  *proposes and reviews* but the deterministic engine seals every verdict and the
  human dispositions it. The refusal discipline means the engine states what it
  will **not** conclude, so nothing is silently decided.
- **Now.** Each disposition is recorded to the tamper-evident trail with a
  timestamp — the beginnings of a defensible decision record.
- **Next.** Actor identity on the trail (who signed off); require explicit human
  confirmation before an agent-initiated disposition becomes final; engagement
  sign-off.

## Track 4 — Accessible: usable by non-technical people *and* agents

- **Done.** Agent access via MCP; the operable studio; the shareable verdict
  ledger artifact.
- **Now.** (Planned copy, not built this turn.) A plain-language quickstart, a
  glossary mapping the tool's terms to audit terms, and a clear "what this is /
  isn't (not a CPA opinion)" page.
- **Next.** Packaging — a double-click app so a non-technical CPA never sees a
  venv or a terminal. This is a distribution problem, deferred until there's a
  user to hand it to.

---

## Honest sequencing

1. **General client-file wiring** + **tamper-evident trail** (this build) — makes
   it real on client data and defensible about decisions.
2. **One validated engagement** — the credibility keystone.
3. **Security hardening** (signing, encryption, the no-cloud-data rule) — before
   any real client data touches it in anger.
4. **Accessibility** (manual, then packaging) — when there's someone to hand it to.
5. **Document extraction** — last and largest; via the agent path.

Do not build extraction, or model ASC 606/842, before there is a validated
engagement and a user. The differentiator is honesty + receipts + refusal +
local-first — keep selling the true story, not a capability that isn't there yet.
