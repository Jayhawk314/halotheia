# stepgate

**Enforce that a step happened before an action — with tamper-evident proof.**

A tiny, **zero-dependency** gate. Declare that an action requires certain steps to
be completed first; record steps as they happen; then gate the action:

- **AUTHORIZE** — every required step recorded and passing
- **HOLD** — a required step hasn't happened yet
- **BLOCK** — a required step was recorded as FAILED

Every record and decision is sealed into an append-only, hash-chained ledger, so
the audit trail is tamper-evident. Pure Python stdlib — no numpy, no models, no
network. **Microseconds per check.**

```python
from stepgate import StepGate

gate = StepGate("audit.jsonl")
gate.require("deploy_to_prod", ["tests_passed", "change_reviewed"])

gate.record("tests_passed", evidence="CI #4823: 312 passed")
gate.check("deploy_to_prod")            # HOLD — awaiting: change_reviewed

gate.record("change_reviewed", evidence="CR-114 approved by alice")
gate.check("deploy_to_prod")            # AUTHORIZE

gate.verify()                           # True — the ledger has not been altered
```

## Why

Some actions must not happen until a prerequisite step is *demonstrably* done —
and, in regulated or high-consequence settings, until you can *prove* it wasn't
skipped. "If it isn't documented, it didn't happen." stepgate is that control, in
~120 lines you can read, with no infrastructure to stand up.

## Install / vendor

Zero dependencies, so you can `pip install .` or simply copy the `stepgate/`
package folder into your project. Python 3.10+.

```
pip install .          # from this directory
python examples/quickstart.py
python -m pytest -q
```

## API

| Call | What it does |
|---|---|
| `StepGate(ledger_path=None)` | Create a gate. With a path, the ledger persists and rehydrates across processes; without, it's in-memory. |
| `.require(action, steps)` | Declare the prerequisite steps for an action (config; re-declare each run). |
| `.record(step, ok=True, evidence=None)` | Record that a step happened. `ok=False` marks it FAILED. Evidence is hashed into the ledger, not stored. |
| `.check(action) -> Decision` | Gate the action → `Decision(outcome, missing, failed, reason)`. Sealed into the ledger. |
| `.guard(action, requires=, mode=, on_blocked=)` | Decorator to gate an existing function. `mode="observe"` logs but never blocks (safe rollout); `mode="enforce"` blocks. |
| `.progress(action) -> dict` | `{done, remaining, failed}` — render a checklist instead of a bare "denied". |
| `.verify() -> bool` | Re-derive the hash chain; `False` if any entry was altered. |
| `.ledger` | The sealed entries (for export to an auditor). |

**Adopting it without over-gating:** see [ADOPTION.md](ADOPTION.md) — the 4
questions for what to gate, the observe→enforce rollout, and turning a HOLD into a
next step instead of a wall.

## Not this

stepgate enforces *that a step was recorded*, not that the step was done
correctly — it certifies procedure, not truth. It's a deterministic control, not
a judge. That's the point: it can't be talked out of a required step, and its
verdict is a receipt you can open.
