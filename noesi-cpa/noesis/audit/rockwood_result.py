# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""Print the Rockwood coverage map and referential-integrity findings.

    python -m noesis.audit.rockwood_result [path/to/ACL_Rockwood.ACL]

Whole-company real data with no answer key: this reports what was mapped, what
the reader refused, which procedures Rockwood supports, and the referential
orphans found — it does not report precision/recall, because there are no labels.
"""

from __future__ import annotations

import sys
from pathlib import Path

from noesis.audit.rockwood import build_engagement, coverage_report

_DEFAULT = Path("data/external/audit/acl_sample/extracted/ACL_Rockwood/ACL_Rockwood.ACL")


def main(argv: list[str] | None = None) -> int:
    argv = argv if argv is not None else sys.argv[1:]
    acl = Path(argv[0]) if argv else _DEFAULT
    if not acl.exists():
        print(f"ACL project not found: {acl}")  # noqa: T201
        return 2

    e = build_engagement(str(acl))
    r = coverage_report(str(acl))
    print(f"engagement: {e.company} -- FYE {e.fye}  (real data, no answer key)")  # noqa: T201
    print(f"tables mapped: {r['tables_mapped']}\n")  # noqa: T201

    print("COVERAGE  (table: rows, refused native columns)")  # noqa: T201
    for name, c in r["tables"].items():
        refused = f"  REFUSED: {c['refused_fields']}" if c["refused_fields"] else ""
        print(f"  {name:<24} {c['rows']:>7} rows  {c['fields']:>2} fields{refused}")  # noqa: T201

    ri = r["referential_integrity"]
    print("\nREFERENTIAL INTEGRITY  (child -> parent master; orphan = no counterpart)")  # noqa: T201
    for j in ri["joins_run"]:
        mark = f"  <== {j['orphans']} ORPHANS" if j["orphans"] else "  ok"
        print(f"  {j['join']:<48} {j['child_rows']:>7} rows{mark}")  # noqa: T201
    for j in ri["joins_refused"]:
        print(f"  {j['join']:<48}  REFUSED: {j['reason']}")  # noqa: T201
    print(f"\ntotal referential orphans: {ri['orphan_total']}")  # noqa: T201

    ap = r["ap_recovery"]
    print("\nAP RECOVERY  (via noesis.ap on Payments/Vouchers)")  # noqa: T201
    for c in ap["checks_ran"]:
        print(f"  {c['check']:<26} {c['rows']:>7} rows  {c['findings']} findings")  # noqa: T201
    for c in ap["checks_refused"]:
        print(f"  {c['check']:<26} REFUSED: {c['reason']}")  # noqa: T201
    print(f"  recovered: ${ap['recovered']:,.2f}")  # noqa: T201

    print("\nREFUSED PROCEDURES  (honestly out of scope for this corpus)")  # noqa: T201
    for name, reason in r["refused_procedures"].items():
        print(f"  {name}: {reason}")  # noqa: T201

    receipts_ok = all(len(v.receipt_id) == 64 for v in r["findings"])
    print(f"\ncanonical receipts: {'valid' if receipts_ok else 'INVALID'} "  # noqa: T201
          f"({len(r['findings'])} ORPHAN verdicts sealed)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
