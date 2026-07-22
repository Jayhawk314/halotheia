# Adopting stepgate without over-gating

The failure mode of any gate is putting it everywhere — friction piles up and
people rip it out. This is how to apply stepgate to a real workflow *manageably*:
gate the few actions that matter, roll it out safely, and turn a HOLD into a
helpful next step instead of a wall.

## 1. Pick what to gate — the 4 questions

For each candidate action, gate it **only if you answer yes to all four**:

1. **Consequential?** Is it costly, irreversible, or externally visible? (a deploy, a payment, a refund, a record release — not a draft save)
2. **Has a real prerequisite?** Is there a step that genuinely must happen first?
3. **Is skipping plausible?** Could it actually get skipped under pressure?
4. **Must you be able to prove it?** Would an auditor, a customer, or an incident review ask "did the step happen"?

If any answer is no, **don't gate it.** Reversible, cheap, low-stakes actions
stay ungated. Most actions in any system should stay ungated.

## 2. Start with exactly one gate

Pick your single highest-stakes action. Model it:

```python
gate = StepGate("audit.jsonl")
gate.require("issue_refund", ["return_confirmed", "amount_within_policy"])
```

Name steps after the *fact that must be true*, not the tool that checks it —
`return_confirmed`, not `queried_wms`. That keeps the gate readable and lets you
change how a step is verified without touching the gate.

## 3. Roll out in three phases

Never flip straight to hard enforcement. Use `guard(...)` and move through:

**Phase 1 — Observe.** Wrap the action but change nothing:

```python
@gate.guard("issue_refund", requires=["return_confirmed"], mode="observe")
def issue_refund(order): ...
```

`observe` runs the function every time but seals the verdict to the ledger. Let it
run for a week, then read the ledger for what it *would* have stopped:

```python
would_block = [e for e in gate.ledger
               if e["type"] == "decision" and e["outcome"] != "AUTHORIZE"]
```

If it would have blocked things that were actually fine, your steps are wrong —
tune them here, with zero user impact.

**Phase 2 — Enforce, softly.** Flip `mode="enforce"` and route blocks to a human
instead of failing hard:

```python
@gate.guard("issue_refund", mode="enforce", on_blocked=send_to_review_queue)
def issue_refund(order): ...
```

**Phase 3 — Enforce.** Once you trust it, drop `on_blocked` and a non-AUTHORIZE
verdict raises `Blocked`.

## 4. Make HOLD a next step, not a wall (the UX)

A gate that just says "denied" is the thing users hate. Use `progress()` to show
a checklist:

```python
p = gate.progress("issue_refund")
# {"done": ["amount_within_policy"], "remaining": ["return_confirmed"], "failed": []}
```

Render it as *"1 of 2 done — still needed: confirm the return"* with a link to do
it. The `Decision` you get back also names exactly what's missing
(`decision.missing`, `decision.reason`). Rules:

- **Always name the missing step and how to clear it.** Never a bare refusal.
- **Show progress**, so it reads like a checklist the user is completing.
- **Reserve BLOCK for real failures** (a step recorded as failed), and say which.

## Anti-patterns

- **Gating everything.** The fastest way to get it removed. Gate the few actions
  from step 1.
- **Gating reversible work.** Editing a draft, running a read — no gate.
- **Hard-blocking with no path forward.** If the user can't see how to clear the
  HOLD, you built a wall, not a gate.
- **Steps named after tools.** `return_confirmed` (fact), not `ran_wms_check` (tool).

## The shape of a managed rollout

```
one gate  ->  observe (watch the ledger)  ->  enforce softly (route to a human)
          ->  enforce  ->  add the next gate
```

One action at a time, observe before enforce, checklist not wall. That's how it
stays manageable.
