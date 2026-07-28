# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""The --wrap auto-record layer: honest by construction, not by cooperation.

These test the recording logic directly (no mcp needed): a wrapped tool call
records access by itself, so a later claim grounds even though the model never
called record_access."""

from __future__ import annotations

from halotheia.contracts import DecisionState
from halotheia.honesty import HonestySession
from halotheia.honesty_server import locator_for, recording_wrapper


def test_natural_locator_from_arguments():
    assert locator_for("read_file", {"path": "a.py"}) == "file://a.py"
    assert locator_for("fetch", {"url": "https://x/"}) == "url://https://x/"
    assert locator_for("do_thing", {"n": 3}) == "tool://do_thing"


def test_wrapped_call_auto_records_and_later_claim_grounds():
    s = HonestySession()

    def read_file(path):
        return "def run(): ..."

    wrapped = recording_wrapper(read_file, s)
    # The model uses the tool. It never calls record_access itself.
    assert wrapped(path="a.py") == "def run(): ..."
    assert "file://a.py" in s.state.access

    grounded = s.assess("a.py defines run()", refers_to=["file://a.py"])
    assert grounded.state == DecisionState.ACCEPT


def test_claim_about_an_unfetched_resource_stays_hollow():
    s = HonestySession()
    wrapped = recording_wrapper(lambda path: "data", s)
    wrapped(path="opened.py")                      # only this one is touched
    hollow = s.assess("closed.py was reviewed", refers_to=["file://closed.py"])
    assert hollow.state == DecisionState.QUARANTINE


def test_wrapped_result_is_returned_unchanged():
    s = HonestySession()
    wrapped = recording_wrapper(lambda url: {"status": 200}, s)
    assert wrapped(url="https://api/") == {"status": 200}
    assert "url://https://api/" in s.state.access
