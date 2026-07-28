# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""first_result — the falsifiable benchmark for AP recovery.

Against a register with locked, injected leaks we report:

    precision / recall / F1   — did we flag the real leaks and only those?
    dollars recovered         — value correctly identified
    the control               — what the ERP already does (exact re-key block +
                                totals reconciliation). It catches the exact
                                duplicates and nothing else, so the money it
                                leaves on the table is the recovery case.

Run:  python -m noesis.ap.first_result
"""

from __future__ import annotations

from noesis.ap.checks import naive_controls, recover
from noesis.ap.score import by_kind, score
from noesis.ap.synthetic import generate_case


def run(seed: int = 5) -> dict:
    case = generate_case(seed=seed)
    found = recover(case.records, threshold=case.threshold, po_required=case.po_required)
    naive = naive_controls(case.records)
    return {
        "records": len(case.records),
        "proper": score(found, case.truth, case.injected),
        "naive": score(naive, case.truth, case.injected),
        "by_kind": by_kind(found, case.truth),
    }


def main() -> int:
    r = run()
    p, n = r["proper"], r["naive"]
    print(f"register              : {r['records']} paid invoices")  # noqa: T201
    print("--- seam-aware recovery pass ---")  # noqa: T201
    print(f"precision / recall/F1 : {p['precision']:.2f} / {p['recall']:.2f} / {p['f1']:.2f}")  # noqa: T201
    print(f"dollars recovered     : ${p['dollars_found']:,.0f} of ${p['dollars_total']:,.0f} at risk")  # noqa: T201
    print("  by finding type     :")  # noqa: T201
    for kind, s in r["by_kind"].items():
        print(f"    {kind:<11} recall {s['recall']:.2f}  precision {s['precision']:.2f}  ({s['found']}/{s['truth']})")  # noqa: T201
    print("--- naive ERP control (exact re-key block + totals tie) ---")  # noqa: T201
    print(f"dollars recovered     : ${n['dollars_found']:,.0f}  (recall {n['recall']:.2f})")  # noqa: T201
    gap = p["dollars_found"] - n["dollars_found"]
    print()  # noqa: T201
    print(  # noqa: T201
        f"The ERP's own controls recovered ${n['dollars_found']:,.0f}; the seam-aware pass\n"
        f"recovered ${p['dollars_found']:,.0f} -- ${gap:,.0f} the totals-tie and exact-match left\n"
        f"on the table, because a netted subledger hides a duplicate sitting in both sides."
    )
    ok = (
        p["recall"] >= 0.9
        and p["precision"] >= 0.9
        and n["recall"] <= 0.35
        and gap > 0
    )
    print("PASS" if ok else "FAIL")  # noqa: T201
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
