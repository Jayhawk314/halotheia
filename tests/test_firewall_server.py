# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""The hosted firewall: gate -> review -> resolve -> ledger over real HTTP.

Starts the stdlib server on an ephemeral port and drives it end to end.
"""

from __future__ import annotations

import importlib.util
import json
import sys
import threading
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

_spec = importlib.util.spec_from_file_location(
    "firewall_server_example", ROOT / "examples" / "firewall_server.py")
_ex = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = _ex
_spec.loader.exec_module(_ex)

from halotheia.firewall import AgentFirewall  # noqa: E402
from halotheia.review_queue import ReviewCoordinator  # noqa: E402


def _json(url, body=None):
    if body is None:
        return json.loads(urllib.request.urlopen(url).read())
    req = urllib.request.Request(
        url, data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json"}, method="POST")
    return json.loads(urllib.request.urlopen(req).read())


def test_hosted_gate_review_resolve_ledger(tmp_path):
    coord = ReviewCoordinator(AgentFirewall(ledger_path=str(tmp_path / "a.jsonl")))
    server = _ex.make_server(coord, port=0)
    base = f"http://127.0.0.1:{server.server_address[1]}"
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        refund = {
            "action": "refund order 4471", "belief": "order 4471 was returned",
            "subject": "order-4471", "relation": "return_status", "obj": "returned",
            "refers_to": ["returns://order-4471"],
        }
        gated = _json(base + "/gate", refund)
        assert gated["outcome"] == "HOLD"
        rid = gated["review_id"]

        pending = _json(base + "/reviews")["pending"]
        assert [r["id"] for r in pending] == [rid]

        resolved = _json(base + f"/reviews/{rid}/resolve",
                         {"approve": True, "reviewer": "alice", "note": "confirmed"})
        assert resolved["outcome"] == "AUTHORIZE"

        ledger = _json(base + "/ledger")
        assert ledger["integrity_ok"] is True
        assert _json(base + "/reviews")["pending"] == []
    finally:
        server.shutdown()
        thread.join(timeout=5)
