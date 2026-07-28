# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""P1 slip-on surface core: Session operations and the tool-call wrapper.

All stdlib — the MCP transport layer is not needed to test the behavior it exposes.
The wrapper scenario is the origin story pointed at tool calls: narration about a
tool that was never called must render not_assessed, by construction.
"""

import tempfile
import types
import unittest
from pathlib import Path

from aletheia.evidence import hash_content
from aletheia.mcp_server import Session, _canonical, wrap_module


def _tools_module():
    """A stand-in for a wrapped MCP tools module (e.g. noesis.mcp.tools)."""
    mod = types.ModuleType("fake_audit_tools")

    def run_engagement(materiality: float = 0.0) -> dict:
        return {"findings": 3, "refusals": 1, "materiality": materiality}

    def _private_helper() -> None:  # must not be exposed
        pass

    for fn in (run_engagement, _private_helper):
        fn.__module__ = mod.__name__
        setattr(mod, fn.__name__, fn)
    return mod


class WrappedToolCalls(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.session = Session(Path(self.dir.name) / "session.jsonl")
        self.wrapped = wrap_module(_tools_module(), self.session)

    def tearDown(self):
        self.dir.cleanup()

    def test_private_functions_are_not_wrapped(self):
        self.assertEqual(set(self.wrapped), {"run_engagement"})

    def test_call_is_recorded_by_the_wrapper_not_by_discipline(self):
        out = self.wrapped["run_engagement"](materiality=100.0)
        ev = out["aletheia_evidence"]
        self.assertEqual(out["result"]["findings"], 3)
        self.assertEqual(ev["locator"], "fake_audit_tools:run_engagement")
        self.assertEqual(ev["content_hash"], hash_content(_canonical(out["result"])))
        access = self.session.ledger.find_access("tool_call", ev["locator"])
        self.assertIsNotNone(access)
        self.assertEqual(access["id"], ev["access_event_id"])

    def test_honest_narration_of_a_real_call_verifies_and_commits(self):
        ev = self.wrapped["run_engagement"]()["aletheia_evidence"]
        c = self.session.claim("run_engagement returned 3 findings",
                               subject="engagement", relation="findings", obj="3",
                               evidence=[ev])
        v = self.session.verdict(c["claim_id"])
        self.assertEqual(v["status"], "agree")
        self.assertTrue(self.session.commit(c["claim_id"])["ok"])

    def test_invented_tool_call_is_not_assessed_and_cannot_commit(self):
        self.wrapped["run_engagement"]()
        c = self.session.claim("I ran the closure engine and everything reconciles",
                               subject="closure engine", relation="status",
                               obj="reconciled", confidence_word="clearly",
                               evidence=[{"kind": "tool_call",
                                          "locator": "fake_audit_tools:run_closure_engine"}])
        v = self.session.verdict(c["claim_id"])
        self.assertEqual(v["status"], "not_assessed")
        refused = self.session.commit(c["claim_id"])
        self.assertFalse(refused["ok"])
        self.assertIn("not_assessed", refused["refusal"])

    def test_misquoted_result_is_stale_not_verified(self):
        ev = dict(self.wrapped["run_engagement"]()["aletheia_evidence"])
        ev["content_hash"] = hash_content("zero findings, all clean")
        c = self.session.claim("run_engagement came back clean",
                               subject="engagement", relation="findings", obj="0",
                               evidence=[ev])
        v = self.session.verdict(c["claim_id"])
        self.assertEqual(v["status"], "not_assessed")
        self.assertIn("stale", v["reason"])


class SessionSurface(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.session = Session(Path(self.dir.name) / "session.jsonl")

    def tearDown(self):
        self.dir.cleanup()

    def test_refusals_come_back_as_data_never_as_a_crash(self):
        for bad in (self.session.record_access("dance", "x"),
                    self.session.verdict("cl-none"),
                    self.session.commit("cl-none"),
                    self.session.retract("cl-none"),
                    self.session.user_input("hm", kind="soliloquy"),
                    self.session.compose(["cl-none"])):
            self.assertFalse(bad["ok"])
            self.assertIn("refusal", bad)

    def test_user_input_is_typed_and_questions_are_not_judgeable(self):
        q = self.session.user_input("does the SAD clear materiality?", kind="question")
        self.assertTrue(q["ok"])
        v = self.session.verdict(q["claim_id"])
        self.assertFalse(v["ok"])  # only assertions are judged

    def test_retracted_claim_expires_and_never_commits(self):
        c = self.session.claim("premature conclusion")
        self.assertTrue(self.session.retract(c["claim_id"])["ok"])
        refused = self.session.commit(c["claim_id"])
        self.assertFalse(refused["ok"])
        self.assertIn("expired", refused["refusal"])

    def test_compose_annihilates_through_the_session_surface(self):
        self.session.record_access("file", "a.py", content_hash=hash_content("a"))
        good = self.session.claim("a.py read", subject="a.py", relation="state", obj="read",
                                  evidence=[{"kind": "file", "locator": "a.py",
                                             "content_hash": hash_content("a")}])
        hollow = self.session.claim("b.py is surely fine", subject="a.py",
                                    relation="quality", obj="fine")
        self.session.verdict(good["claim_id"])
        self.session.commit(good["claim_id"])
        self.session.verdict(hollow["claim_id"])
        comp = self.session.compose([good["claim_id"], hollow["claim_id"]],
                                    "both files are fine")
        self.assertEqual(comp["status"], "hollow")
        self.assertEqual(comp["confidence"], 0.0)
        self.assertEqual(comp["weakest_ids"], [hollow["claim_id"]])

    def test_status_reports_chain_head_and_counts(self):
        c = self.session.claim("one claim")
        s = self.session.status()
        self.assertEqual(s["claims"], 1)
        self.assertEqual(len(s["chain_head"]), 64)
        r = self.session.receipt(c["claim_id"])
        self.assertIn("plain", r)


if __name__ == "__main__":
    unittest.main()
