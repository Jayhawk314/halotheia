"""stepgate: AUTHORIZE / HOLD / BLOCK, tamper-evidence, persistence. Pure stdlib."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from stepgate import Outcome, StepGate


def test_hold_until_all_steps_recorded(tmp_path):
    gate = StepGate(tmp_path / "a.jsonl")
    gate.require("deploy", ["tests_passed", "reviewed"])

    assert gate.check("deploy").outcome is Outcome.HOLD          # nothing done
    gate.record("tests_passed", evidence="CI #1: 312 passed")
    d = gate.check("deploy")
    assert d.outcome is Outcome.HOLD and d.missing == ("reviewed",)
    gate.record("reviewed", evidence="approved by alice")
    assert gate.check("deploy").outcome is Outcome.AUTHORIZE


def test_failed_step_blocks(tmp_path):
    gate = StepGate(tmp_path / "a.jsonl")
    gate.require("deploy", ["tests_passed"])
    gate.record("tests_passed", ok=False, evidence="CI #2: 3 failed")
    d = gate.check("deploy")
    assert d.outcome is Outcome.BLOCK and d.failed == ("tests_passed",)


def test_unconstrained_action_is_authorized(tmp_path):
    gate = StepGate(tmp_path / "a.jsonl")
    assert gate.check("anything").outcome is Outcome.AUTHORIZE     # no requirements declared


def test_ledger_is_tamper_evident(tmp_path):
    gate = StepGate(tmp_path / "a.jsonl")
    gate.require("deploy", ["reviewed"])
    gate.record("reviewed", evidence="approved")
    gate.check("deploy")
    assert gate.verify() is True

    gate._chain[1]["ok"] = False          # forge a recorded step after the fact
    assert gate.verify() is False


def test_state_persists_across_instances(tmp_path):
    path = tmp_path / "a.jsonl"
    g1 = StepGate(path)
    g1.record("tests_passed", evidence="CI")
    # A fresh instance (e.g. a separate process) rehydrates recorded steps.
    g2 = StepGate(path)
    g2.require("deploy", ["tests_passed"])
    assert g2.check("deploy").outcome is Outcome.AUTHORIZE
