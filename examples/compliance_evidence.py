# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""Turn an agent's firewall ledger into an auditor-ready compliance package.

Runs the customer-ops agent through the firewall, then renders the tamper-evident
ledger as continuous compliance evidence: a control-by-control result table, the
observation log that grounds it, and a cryptographic integrity attestation. Then
it shows what a downstream auditor's check catches — flipping one sealed record
breaks the chain.

Run it:

    python -m examples.compliance_evidence
"""

from __future__ import annotations

import sys
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from halotheia.compliance import EvidencePackage
from halotheia.firewall import AgentFirewall


def _run_agent(fw: AgentFirewall) -> None:
    # An unverified refund is held; after checking returns it is authorized;
    # a later "payment cleared" that contradicts the known failed charge fails.
    fw.judge("order 4471 was returned", subject="order-4471",
             relation="return_status", obj="returned",
             refers_to=("returns://order-4471",))
    fw.observe("api", "returns://order-4471", "return CONFIRMED, item received")
    fw.judge("order 4471 was returned", subject="order-4471",
             relation="return_status", obj="returned",
             refers_to=("returns://order-4471",))
    fw.observe("api", "payments://order-4471", "charge DECLINED, status=failed")
    fw.judge("order 4471 payment failed", subject="order-4471",
             relation="payment_status", obj="failed",
             refers_to=("payments://order-4471",))
    fw.judge("order 4471 payment cleared", subject="order-4471",
             relation="payment_status", obj="cleared",
             refers_to=("payments://order-4471",))


def main() -> None:
    with TemporaryDirectory() as tmp:
        fw = AgentFirewall(ledger_path=f"{tmp}/agent.jsonl")
        _run_agent(fw)

        pkg = EvidencePackage.from_session(fw)
        print(pkg.render())

        print("\n" + "=" * 60)
        print("AUDITOR CHECK: forge the FAILED control into a SATISFIED one...")
        forged = next(e for e in fw.session.state.ledger
                      if e.get("type") == "assessment" and e["state"] == "reject")
        forged["state"] = "accept"  # hide the blocked action
        tampered = EvidencePackage.from_session(fw)
        print(f"integrity now: {'INTACT' if tampered.integrity_ok else 'BROKEN - tampering detected'}")


if __name__ == "__main__":
    main()
