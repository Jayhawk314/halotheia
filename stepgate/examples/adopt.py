"""Applying stepgate to a real flow, manageably: observe -> enforce, HOLD as a
checklist. Run: python examples/adopt.py"""

import sys
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from stepgate import Blocked, StepGate


def render_hold(decision, gate):
    """Turn a HOLD into a next step the user can act on — not a bare 'denied'."""
    p = gate.progress(decision.action)
    done, remaining = len(p["done"]), p["remaining"]
    return (f"  held: {len(p['done'])}/{len(p['required'])} steps done. "
            f"still needed: {', '.join(remaining)}")


def main() -> None:
    with TemporaryDirectory() as tmp:
        gate = StepGate(f"{tmp}/audit.jsonl")

        # ---- Phase 1: OBSERVE — wrap the action, change nothing ----
        @gate.guard("issue_refund", requires=["return_confirmed"], mode="observe")
        def issue_refund_observed(order):
            return f"refund issued for {order}"

        print("PHASE 1 · observe (runs anyway, but records what it would block):")
        print("  ", issue_refund_observed("order-4471"))
        would_block = [e for e in gate.ledger
                       if e["type"] == "decision" and e["outcome"] != "AUTHORIZE"]
        print(f"   ledger flags {len(would_block)} action(s) it *would* have held\n")

        # ---- Phase 2: ENFORCE softly — route holds to a human, with a checklist ----
        @gate.guard("issue_refund", mode="enforce",
                    on_blocked=lambda d: render_hold(d, gate))
        def issue_refund(order):
            return f"refund issued for {order}"

        print("PHASE 2 · enforce, HOLD rendered as a next step:")
        print(issue_refund("order-4471"))          # held — shows the checklist

        gate.record("return_confirmed", evidence="WMS: item received, RMA-77")
        print("  (agent confirms the return...)")
        print("  ", issue_refund("order-4471"))    # now authorized -> runs

        print(f"\ntamper-evident trail intact: {gate.verify()}")


if __name__ == "__main__":
    main()
