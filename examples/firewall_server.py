# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""The epistemic firewall as a hosted service (stdlib only).

Exposes the firewall + HOLD review queue + tamper-evident ledger over HTTP:

    POST /gate                  {action, belief, subject, relation, obj, refers_to}
                                -> {outcome, review_id}
    GET  /reviews               -> [pending reviews]
    POST /reviews/<id>/resolve  {approve, reviewer, note}  -> {outcome}
    GET  /ledger                -> compliance summary (integrity + counts)

Run the built-in end-to-end demo (starts the server, drives it, shuts down):

    python -m examples.firewall_server

No third-party dependencies — this is the reference host; a production deployment
would swap this for a real web framework and a persistent, replicated ledger.
"""

from __future__ import annotations

import json
import sys
import threading
import urllib.request
from dataclasses import asdict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from halotheia.compliance import EvidencePackage
from halotheia.firewall import AgentFirewall
from halotheia.review_queue import ReviewCoordinator


def make_server(coordinator: ReviewCoordinator, port: int = 0) -> ThreadingHTTPServer:
    class Handler(BaseHTTPRequestHandler):
        coord = coordinator

        def log_message(self, *args):  # keep the demo output clean
            pass

        def _send(self, code: int, body: dict) -> None:
            payload = json.dumps(body).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def _read_json(self) -> dict:
            length = int(self.headers.get("Content-Length", 0))
            return json.loads(self.rfile.read(length) or b"{}")

        def do_GET(self):
            if self.path == "/reviews":
                self._send(200, {"pending": [asdict(r) for r in self.coord.pending()]})
            elif self.path == "/ledger":
                pkg = EvidencePackage.from_session(self.coord.firewall)
                self._send(200, pkg.summary())
            else:
                self._send(404, {"error": "not found"})

        def do_POST(self):
            if self.path == "/gate":
                body = self._read_json()
                outcome, review_id = self.coord.gate(
                    action=body["action"], belief=body["belief"],
                    subject=body["subject"], relation=body["relation"],
                    obj=body["obj"], refers_to=tuple(body.get("refers_to", ())),
                )
                self._send(200, {"outcome": outcome.value, "review_id": review_id})
            elif self.path.startswith("/reviews/") and self.path.endswith("/resolve"):
                review_id = self.path[len("/reviews/"):-len("/resolve")]
                body = self._read_json()
                try:
                    outcome = self.coord.resolve(
                        review_id, approve=bool(body["approve"]),
                        reviewer=body.get("reviewer", "unknown"), note=body.get("note", ""))
                except (KeyError, ValueError) as exc:
                    self._send(400, {"error": str(exc)})
                    return
                self._send(200, {"outcome": outcome.value})
            else:
                self._send(404, {"error": "not found"})

    return ThreadingHTTPServer(("127.0.0.1", port), Handler)


def _post(base: str, path: str, body: dict) -> dict:
    req = urllib.request.Request(
        base + path, data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json"}, method="POST")
    return json.loads(urllib.request.urlopen(req).read())


def _get(base: str, path: str) -> dict:
    return json.loads(urllib.request.urlopen(base + path).read())


def _demo() -> None:
    with TemporaryDirectory() as tmp:
        coord = ReviewCoordinator(AgentFirewall(ledger_path=f"{tmp}/agent.jsonl"))
        server = make_server(coord, port=0)
        base = f"http://127.0.0.1:{server.server_address[1]}"
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            refund = {
                "action": "issue a $500 refund on order 4471",
                "belief": "order 4471 was returned",
                "subject": "order-4471", "relation": "return_status", "obj": "returned",
                "refers_to": ["returns://order-4471"],
            }
            print("POST /gate  (agent asks to refund, unverified)")
            print("  ->", _post(base, "/gate", refund))

            print("GET  /reviews  (a human sees the held action)")
            reviews = _get(base, "/reviews")["pending"]
            print("  ->", [{"id": r["id"], "action": r["action"]} for r in reviews])

            rid = reviews[0]["id"]
            print(f"POST /reviews/{rid}/resolve  (human approves after checking WMS)")
            print("  ->", _post(base, f"/reviews/{rid}/resolve",
                                {"approve": True, "reviewer": "alice", "note": "confirmed in WMS"}))

            print("GET  /ledger  (tamper-evident compliance summary)")
            print("  ->", _get(base, "/ledger"))
        finally:
            server.shutdown()


if __name__ == "__main__":
    _demo()
