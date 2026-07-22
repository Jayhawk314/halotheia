# Product: the Epistemic Firewall for AI Agents

*The single productization bet, chosen by market filter, validated against the
competitive landscape, and prototyped end-to-end. See `examples/agent_firewall.py`
(run) and `tests/test_agent_firewall.py` (proven).*

## One line

**A deterministic, tamper-evident gate that stops an AI agent from acting on a
belief it never verified — or one that contradicts known truth.**

## The gap (validated July 2026)

The agent-guardrail market is real and racing, but every player answers the same
question: **"is this action *permitted*?"** — budget caps, tool-eligibility,
permission policy, signed authorization data. (Even the deterministic ones:
arXiv "Before the Tool Call," AWS Bedrock AgentCore payment caps, tool-eligibility
engines.)

**Nobody checks the belief the action rests on.** A budget cap will happily let
an agent that is *allowed* to issue refunds issue one for a return that never
happened. Permission says yes; the belief was a hallucination. That epistemic
layer is missing — and it is exactly what this court does.

| layer | question | who has it |
|---|---|---|
| permission / policy | is this action allowed? | crowded (Salesforce, AWS, Obsidian, many) |
| budget / rate | is it within limits? | crowded |
| **epistemic (this)** | **is the belief behind it verified, and does it contradict known state?** | **open** |

The two layers are complementary. This is the missing one, and it sits *below*
the permission check: even a fully-permitted action is refused if its belief is
hollow or conflicting.

## Why this court wins here (all four properties are load-bearing)

1. **Deterministic judge** — you cannot gate a hallucinating agent with another
   LLM ("second-agent review" reintroduces the failure). The judge is mechanical.
2. **Refusal is first-class** — HOLD/BLOCK are real outputs; an unverifiable
   belief stops the action instead of being rounded up to "probably fine."
3. **Tamper-evident receipt** — the hash-chained ledger is the record you need
   the day an agent's action is disputed (chargeback, audit, incident, lawsuit).
4. **Coherence over known state** — the belief is checked for contradiction
   against what was already established (the CONFLICT → BLOCK path), and can be
   checked against a knowledge graph (the COG/ZFC axis) for richer domains.

Cost is a non-issue: ~130µs/claim, pure Python, so it runs inline before every
tool call and the agent's own latency hides it completely.

## First sellable feature (the MVP wedge)

**"Proof-carrying tool calls."** A drop-in wrapper around an agent's tool/function
layer: before a *write* action (payment, refund, ticket close, record update,
infra change) executes, its stated justification must clear the firewall.

- Grounded in a recorded observation → **AUTHORIZE**, seal the receipt, proceed.
- Never actually verified → **HOLD**, escalate to a human queue.
- Contradicts a committed fact → **BLOCK**.

Output per action: `AUTHORIZE | HOLD | BLOCK` + an opened receipt. Deliverable is
the ledger — a defensible, tamper-evident trail of *why every consequential agent
action was allowed.*

Already prototyped: `examples/agent_firewall.py` runs a customer-ops agent through
a hollow refund (HOLD), a verified refund (AUTHORIZE), and a "payment cleared"
release that contradicts the known failed charge (BLOCK), with an intact ledger.

## Beachhead customers

Highest-liability agent write-actions first, where a wrong "verified" is direct
money or regulatory exposure:

1. **Autonomous customer-ops / fintech agents** (refunds, credits, account
   changes) — the prototype's scenario; chargeback + dispute exposure.
2. **Agentic payments / procurement** — pairs with the budget-cap layer everyone
   already ships; this adds the belief check they lack.
3. **Regulated-industry copilots that write** (healthcare, insurance, finance) —
   the tamper-evident trail is compliance evidence (the second revenue path).

## Two judges: grounding and coherence

The firewall ships with two interchangeable judges behind the same
AUTHORIZE / HOLD / BLOCK verdict, so you pay for reasoning only where it earns it:

| Judge | Question | Engine | Cost |
|---|---|---|---|
| **Grounding** (`halotheia.firewall`, the hook) | *Did you actually observe this?* | deterministic honesty core | ~130µs, no deps |
| **Coherence** (`halotheia.coherence_firewall`) | *Does this belief cohere with the verified knowledge graph?* | real **COG + ZFC/CAT** dual engine | heavier, numpy |

The grounding judge is the plan-native, zero-token slice (a file-read check).
The **coherence judge is where the KOMPOSOS math earns its place in the product**:
it routes an agent's belief through the real COG judge and the ZFC/CAT dual
engine against a knowledge graph, authorizing only when both back it — proven in
`examples/coherence_firewall_demo.py` (a logistics agent's fulfillment belief
AUTHORIZED when a route supports it, HELD when none does) and
`tests/test_coherence_firewall.py`. This is the bridge that makes the money
product and the math one system, not two.

## Monetization

- **Land:** per-agent / per-action metered gate (the epistemic firewall SDK).
- **Expand:** the receipt ledger sold as **continuous compliance evidence** — the
  same artifact, sold to the GRC/audit budget (proven buyers, EU AI Act tailwind).
  This is candidate #2 from the research, and it's the *same engine*, so one build
  serves both a usage-based dev-tool motion and a seat-based compliance motion.

## Path from what's built

The engine exists and the firewall is now a first-class package module:
`halotheia.firewall` (`AgentFirewall` / `ActionOutcome`) over the
`halotheia.honesty` core (belief-grounding + conflict detection + tamper-evident
ledger). Two things are already built and tested:

- `examples/agent_firewall.py` — the worked customer-ops scenario (HOLD / AUTHORIZE / BLOCK).
- `examples/agent_tool_loop.py` — **the first framework adapter**: "proof-carrying
  tool calls." `ProofCarryingTools.dispatch()` gates any Anthropic-shaped
  `tool_use` block and returns a `tool_result` (a refused write comes back as an
  `is_error` result telling the model what to verify first, so the agent
  self-corrects). Includes a real Anthropic manual tool loop (`run_with_claude`,
  model `claude-opus-4-8`, `--live`); runs offline by default. Tested in
  `tests/test_agent_tool_loop.py`.

To a shippable MVP from here:

1. More framework adapters (LangChain / LlamaIndex / OpenAI tool loops) reusing
   the same `ProofCarryingTools` dispatch seam.
2. A hosted ledger + a review queue for HOLD escalations.
3. Domain packs: map an agent's write-actions to the beliefs they require
   (the `BeliefSpec` registry pattern).
