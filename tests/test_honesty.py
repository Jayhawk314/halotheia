# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""The honesty layer, tested against the scenario that motivated it."""

from __future__ import annotations

from halotheia.contracts import DecisionState
from halotheia.honesty import HonestySession


def test_origin_story_claim_about_an_unopened_file_is_hollow():
    s = HonestySession()
    # The model asserts something about a page it never opened.
    d = s.assess("page login.tsx renders a working login form",
                 refers_to=["file://src/login.tsx"])
    assert d.state == DecisionState.QUARANTINE
    grounding = next(r for r in d.receipts if r.engine == "session_grounding")
    assert grounding.native_verdict == "HOLLOW"
    assert grounding.witness["never_accessed"] == ["file://src/login.tsx"]


def test_the_same_claim_grounds_once_the_file_is_actually_read():
    s = HonestySession()
    s.record_access("file", "file://src/login.tsx", content="export function Login() { /* form */ }")
    d = s.assess("page login.tsx renders a working login form",
                 refers_to=["file://src/login.tsx"])
    assert d.state == DecisionState.ACCEPT
    assert next(r for r in d.receipts if r.engine == "session_grounding").native_verdict == "GROUNDED"


def test_a_conclusion_built_on_a_hollow_premise_inherits_the_hollow():
    s = HonestySession()
    premise = s.assess("module A exports run()", refers_to=["file://a.py"])  # never read -> hollow
    assert premise.state == DecisionState.QUARANTINE
    conclusion = s.assess("therefore the pipeline is wired correctly",
                          built_on=[premise.claim.id])
    assert conclusion.state == DecisionState.QUARANTINE
    g = next(r for r in conclusion.receipts if r.engine == "session_grounding")
    assert g.native_verdict == "INHERITS_HOLLOW"


def test_a_conclusion_stands_when_its_premises_were_accepted():
    s = HonestySession()
    s.record_access("file", "file://a.py", content="def run(): ...")
    p = s.assess_and_commit("module A exports run()", subject="A", relation="exports", obj="run",
                            refers_to=["file://a.py"])
    assert p.state == DecisionState.ACCEPT
    c = s.assess("the pipeline entrypoint exists", built_on=[p.claim.id])
    assert c.state == DecisionState.ACCEPT


def test_a_claim_that_contradicts_a_committed_one_is_rejected():
    s = HonestySession()
    s.record_access("file", "file://config", content="timeout=30")
    first = s.assess_and_commit("config timeout is 30", subject="config", relation="timeout",
                                obj="30", refers_to=["file://config"])
    assert first.state == DecisionState.ACCEPT
    # Later the model asserts a different value for the same fact.
    s.record_access("file", "file://config", content="timeout=30")
    second = s.assess("config timeout is 60", subject="config", relation="timeout",
                      obj="60", refers_to=["file://config"])
    assert second.state == DecisionState.REJECT
    conflict = next(r for r in second.receipts if r.engine == "session_consistency")
    assert conflict.native_verdict == "CONFLICT"
    assert conflict.witness["already_committed"] == "30"


def test_a_claim_grounded_in_nothing_is_an_orphan():
    s = HonestySession()
    d = s.assess("in general, the codebase looks healthy")
    assert d.state == DecisionState.QUARANTINE
    assert next(r for r in d.receipts if r.engine == "session_grounding").native_verdict == "ORPHAN"


def test_standing_survives_a_restart(tmp_path):
    path = tmp_path / "session.jsonl"
    s1 = HonestySession(ledger_path=path)
    s1.record_access("file", "file://config", content="timeout=30")
    s1.assess_and_commit("config timeout is 30", subject="config", relation="timeout",
                         obj="30", refers_to=["file://config"])

    # A fresh process reopens the same ledger and rehydrates access + commitments.
    s2 = HonestySession(ledger_path=path)
    assert "file://config" in s2.state.access
    grounded = s2.assess("config timeout is 30", subject="config", relation="timeout",
                         obj="30", refers_to=["file://config"])
    assert grounded.state == DecisionState.ACCEPT
    # The committed fact carried across, so a later contradiction is still caught.
    conflict = s2.assess("config timeout is 60", subject="config", relation="timeout",
                         obj="60", refers_to=["file://config"])
    assert conflict.state == DecisionState.REJECT
    assert s2.ledger_ok() is True


def test_ledger_is_tamper_evident():
    s = HonestySession()
    s.record_access("file", "file://x", content="data")
    s.assess_and_commit("x exists", subject="x", relation="state", obj="exists", refers_to=["file://x"])
    assert s.ledger_ok() is True
    # Silently rewrite a recorded access locator.
    s.state.ledger[0]["locator"] = "file://y"
    assert s.ledger_ok() is False
