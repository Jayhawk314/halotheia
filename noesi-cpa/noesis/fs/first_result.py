# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""first_result — the falsifiable benchmark for the Beneish forensic screen.

Against a labeled panel of illustrative firm-years we report:

    recall       — of the manipulator-profile firms, how many the M-score flags
    specificity  — of the clean firms, how many it correctly leaves alone
    precision    — of the firms it flags, how many are manipulators
    refused      — firms it could not score (missing inputs), neither credited
                   nor penalized — the honesty gate, visible in the number

The panel is illustrative (see ``fixtures.py``); the real, non-synthetic path is
``python -m noesis.fs`` against live SEC EDGAR data.

Run:  python -m noesis.fs.first_result
"""

from __future__ import annotations

from noesis.fs.fixtures import labeled_panel
from noesis.fs.panel import run_panel
from noesis.fs.verdicts import beneish_verdict


def run() -> dict:
    cases = labeled_panel()
    result = run_panel(cases)
    # Prove the screen also emits valid, content-addressed canonical receipts.
    verdicts = [beneish_verdict(c.name, c.current.fy, c.current, c.prior) for c in cases]
    result["verdicts"] = verdicts
    return result


def main() -> int:
    r = run()
    s = r["score"]
    print(f"panel                 : {s['n']} firm-years "  # noqa: T201
          f"({s['scored']} scored, {s['refused']} refused)")
    print("--- Beneish M-score screen (published threshold -1.78) ---")  # noqa: T201
    for row in r["rows"]:
        m = "  refused" if row["m"] is None else f"{row['m']:+.3f}"
        flag = "--" if row["flagged"] is None else ("FLAG" if row["flagged"] else "ok")
        print(f"    {row['name']:<14} {row['label']:<6} M {m:>9}  {flag}")  # noqa: T201
    print(f"recall (frauds caught): {_fmt(s['recall'])}   "  # noqa: T201
          f"specificity: {_fmt(s['specificity'])}   precision: {_fmt(s['precision'])}")
    print(f"refused (honesty gate): {s['refused']}  "  # noqa: T201
          "-- scored neither for nor against")
    receipts_ok = all(len(v.receipt_id) == 64 for v in r["verdicts"])
    print(f"canonical receipts    : {'valid' if receipts_ok else 'INVALID'} "  # noqa: T201
          f"({len(r['verdicts'])} verdicts sealed)")
    ok = (
        s["recall"] == 1.0
        and s["specificity"] == 1.0
        and s["precision"] == 1.0
        and s["refused"] >= 1
        and receipts_ok
    )
    print("PASS" if ok else "FAIL")  # noqa: T201
    return 0 if ok else 1


def _fmt(v: float | None) -> str:
    return "n/a" if v is None else f"{v:.2f}"


if __name__ == "__main__":
    raise SystemExit(main())
