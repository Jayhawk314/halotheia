# The Firewall — quickstart

**An epistemic firewall for AI agents.** It stops an agent from acting on a belief
it never verified — or one that contradicts what's known. The judge is
deterministic (never another LLM) and every decision is sealed into a
tamper-evident ledger. See `PRODUCT_AGENT_FIREWALL.md` for the why.

## Use it as a library (3 lines)

```python
from halotheia.firewall import Firewall

fw = Firewall(ledger_path="audit.jsonl")
fw.observe("api", "returns://o1", "return CONFIRMED")   # what the agent actually checked
fw.check("refund o1", "o1 was returned",                # the action + the belief behind it
         subject="o1", relation="return_status", obj="returned",
         refers_to=["returns://o1"])                    # -> AUTHORIZE / HOLD / BLOCK
```

- Belief backed by a real observation → **AUTHORIZE**
- Never verified → **HOLD** (send to a human)
- Contradicts a committed fact → **BLOCK**

Need a reasoning judge for high-stakes domain beliefs? Give it a knowledge graph
and mark the call `high_stakes=True` — that one check escalates to the real
**COG + ZFC/CAT** engines (see `examples/coherence_firewall_demo.py`). Everything
else stays on the cheap, deterministic path.

## Use it in Claude Code — on your plan, no API key, no tokens

The firewall is a deterministic local script, so it rides on your Claude Code
plan with zero token cost. Wire it as a hook (full instructions:
`CLAUDE_CODE_HOOK.md`): it records what Claude reads and blocks edits to files it
never opened. Turn it on by adding a `PreToolUse`/`PostToolUse` entry to
`settings.json`; turn it off by removing it.

## Use it as a service

`python -m examples.firewall_server` runs a stdlib HTTP host exposing
`gate` / `reviews` / `resolve` / `ledger` — the firewall plus a human review queue
for HOLDs, plus the compliance-evidence view of the ledger.

## The audit trail is the product too

Every decision is hash-chained. `halotheia.compliance.EvidencePackage.from_ledger`
renders any firewall ledger into an auditor-ready control summary with a
tamper-evidence attestation (`examples/compliance_evidence.py`).

## Run the demos

```
python -m examples.agent_firewall          # the grounding firewall, narrated
python -m examples.agent_tool_loop         # proof-carrying tool calls (offline)
python -m examples.coherence_firewall_demo # COG + ZFC/CAT judging a belief
python -m examples.firewall_server         # the hosted service, end to end
python -m examples.compliance_evidence     # the ledger as a compliance package
python -m pytest -q                        # the whole suite
```
