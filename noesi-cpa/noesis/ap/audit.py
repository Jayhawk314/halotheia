# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""audit — run the AP-recovery checks on a real public payment register.

    python -m noesis.ap.audit --source ok_vendor --limit 50000
    python -m noesis.ap.audit --file payments.csv --vendor Payee --amount Amount --date "Check Date" --invoice "Warrant"

Live data has no ground truth, so this reports review candidates and dollars at
risk, writes canonical receipts to state/ap_receipts.jsonl, and states plainly
which checks it could not run for lack of fields.
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

from noesis.ap.reader import ColumnMap, fetch_csv, load_records, run_audit
from noesis.ap.verdicts import to_verdict

_STATE = Path(__file__).resolve().parent.parent.parent / "state"

# Verified public sources (Socrata CSV export; no auth). threshold is the
# jurisdiction's PO/approval limit — override with --threshold.
SOURCES: dict[str, dict] = {
    # City of Baton Rouge open checkbook — real, transaction/line-item AP.
    "baton_rouge": {
        "url": "https://data.brla.gov/resource/7qhq-wwsg.csv?$limit={limit}",
        "colmap": ColumnMap(
            vendor="vendor_name", amount="line_item_amount",
            date="invoice_date", invoice_no="invoice_number",
        ),
        "aggregate_keys": ("vendor_name", "invoice_number", "check_number"),
        "threshold": 5000.0,
    },
}


def _colmap_from_args(a: argparse.Namespace) -> ColumnMap:
    return ColumnMap(
        vendor=a.vendor, amount=a.amount, date=a.date, invoice_no=a.invoice,
        po_id=a.po_id, po_amount=a.po_amount, received=a.received,
    )


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="AP-recovery audit of a public payment register")
    p.add_argument("--source", choices=sorted(SOURCES), help="a preset public dataset")
    p.add_argument("--file", help="a local CSV file")
    p.add_argument("--url", help="a CSV URL (e.g. a Socrata resource export)")
    p.add_argument("--limit", type=int, default=50000, help="max rows for a Socrata source")
    p.add_argument("--threshold", type=float, help="PO / approval limit for split detection")
    for col in ("vendor", "amount", "date", "invoice", "po-id", "po-amount", "received"):
        p.add_argument(f"--{col}", default=None)
    p.add_argument("--aggregate", default=None, help="comma-separated columns to group line items into payments")
    p.add_argument("--top", type=int, default=10)
    a = p.parse_args(argv)

    agg: tuple[str, ...] | None = None
    if a.source:
        src = SOURCES[a.source]
        rows = fetch_csv(src["url"].format(limit=a.limit))
        cmap, threshold = src["colmap"], a.threshold or src.get("threshold", 5000.0)
        agg = src.get("aggregate_keys")
    elif a.url or a.file:
        rows = fetch_csv(a.url) if a.url else list(csv.DictReader(Path(a.file).open(encoding="utf-8-sig")))
        cmap, threshold = _colmap_from_args(a), (a.threshold or 5000.0)
        agg = tuple(a.aggregate.split(",")) if a.aggregate else None
    else:
        p.error("give --source, --url, or --file")

    records, meta = load_records(rows, cmap, aggregate_keys=agg)
    result = run_audit(records, cmap, threshold=threshold)
    findings = result["findings"]

    print(f"loaded {meta['loaded']} payments ({meta['skipped']} skipped) over {meta['date_span_days']} days")  # noqa: T201
    print(f"checks run     : {', '.join(result['checks_ran'])}")  # noqa: T201
    for s in result["checks_skipped"]:
        print(f"  not run      : {s}")  # noqa: T201
    by_kind: dict[str, list] = {}
    for f in findings:
        by_kind.setdefault(f.kind, []).append(f)
    print(f"candidates     : {len(findings)}  (${result['dollars_at_risk']:,.0f} at risk)")  # noqa: T201
    for kind, fs in sorted(by_kind.items()):
        print(f"  {kind:<11} {len(fs):>5}  ${sum(x.amount_at_risk for x in fs):,.0f}")  # noqa: T201

    top = sorted(findings, key=lambda f: f.amount_at_risk, reverse=True)[: a.top]
    if top:
        print(f"top {len(top)} by dollars:")  # noqa: T201
        for f in top:
            recs = [r for r in records if r.id in f.record_ids][:1]
            who = recs[0].vendor if recs else "?"
            print(f"  {f.kind:<11} ${f.amount_at_risk:>12,.0f}  {who}  ({f.detail})")  # noqa: T201

    _STATE.mkdir(parents=True, exist_ok=True)
    receipts = _STATE / "ap_receipts.jsonl"
    with receipts.open("w", encoding="utf-8") as fh:
        for f in findings:
            fh.write(json.dumps(to_verdict(f).to_dict(), ensure_ascii=False) + "\n")
    print(f"receipts       : {len(findings)} written to state/ap_receipts.jsonl")  # noqa: T201
    print("(live data has no labels — these are review candidates, not conclusions)")  # noqa: T201
    return 0


if __name__ == "__main__":
    sys.exit(main())
