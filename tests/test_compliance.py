# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""Compliance evidence package: control results + tamper-evidence.

Pure-stdlib (honesty core only). Verifies the package classifies outcomes, lists
the observation base, attests chain integrity, and detects tampering.
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from halotheia.compliance import EvidencePackage
from halotheia.firewall import AgentFirewall


def _seed(fw: AgentFirewall) -> None:
    # NEEDS_REVIEW: unverified belief.
    fw.judge("o1 returned", subject="o1", relation="return_status", obj="returned",
             refers_to=("returns://o1",))
    # SATISFIED: after a real observation.
    fw.observe("api", "returns://o1", "return CONFIRMED")
    fw.judge("o1 returned", subject="o1", relation="return_status", obj="returned",
             refers_to=("returns://o1",))
    # FAILED: contradicts the committed fact.
    fw.judge("o1 not returned", subject="o1", relation="return_status", obj="not_returned",
             refers_to=("returns://o1",))


def test_package_classifies_and_attests(tmp_path):
    fw = AgentFirewall(ledger_path=str(tmp_path / "a.jsonl"))
    _seed(fw)

    pkg = EvidencePackage.from_session(fw)
    s = pkg.summary()

    assert s["integrity_ok"] is True
    assert s["controls_total"] == 3
    assert s["outcomes"] == {"SATISFIED": 1, "NEEDS_REVIEW": 1, "FAILED": 1}
    assert s["observations"] == 1
    # The observation base is captured with its content hash.
    assert pkg.observations[0].locator == "returns://o1"
    assert pkg.observations[0].content_hash.startswith("sha256:")


def test_tampering_breaks_the_attestation(tmp_path):
    fw = AgentFirewall(ledger_path=str(tmp_path / "a.jsonl"))
    _seed(fw)
    assert EvidencePackage.from_session(fw).integrity_ok is True

    # Forge a FAILED control into a SATISFIED one after sealing.
    for entry in fw.session.state.ledger:
        if entry.get("type") == "assessment" and entry["state"] == "reject":
            entry["state"] = "accept"
            break
    assert EvidencePackage.from_session(fw).integrity_ok is False
