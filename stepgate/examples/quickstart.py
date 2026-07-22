"""stepgate quickstart — a deploy gate that requires tests + review."""

import sys
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from stepgate import StepGate


def main() -> None:
    with TemporaryDirectory() as tmp:
        gate = StepGate(f"{tmp}/audit.jsonl")
        gate.require("deploy_to_prod", ["tests_passed", "change_reviewed"])

        print("check before anything is done:")
        print("  ", gate.check("deploy_to_prod"))          # HOLD: awaiting both

        gate.record("tests_passed", evidence="CI run #4823: 312 passed, 0 failed")
        print("after tests pass:")
        print("  ", gate.check("deploy_to_prod"))          # HOLD: awaiting review

        gate.record("change_reviewed", evidence="CR-114 approved by alice")
        print("after review:")
        print("  ", gate.check("deploy_to_prod"))          # AUTHORIZE

        print("\na different run where tests FAILED:")
        gate.record("tests_passed", ok=False, evidence="CI run #4824: 3 failed")
        print("  ", gate.check("deploy_to_prod"))          # BLOCK

        print(f"\ntamper-evident audit trail intact: {gate.verify()}  "
              f"({len(gate.ledger)} sealed entries)")


if __name__ == "__main__":
    main()
