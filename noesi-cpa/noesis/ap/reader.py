# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""reader — ingest a real public payment register into the AP model.

Public "checkbook" data (USAspending, state/city comptroller open data) is messy
and partial: it reliably carries vendor, amount, and date, usually a
document/voucher number, and almost never a PO or goods-receipt. So this reader
maps whatever columns exist into ``Record``s and then reports which checks the
data can honestly support — running duplicate/split when the fields are there and
**refusing** overbill/no-PO/no-receipt when they are not, rather than fabricating
a three-way match no one can back.

There is no ground truth on live data, so real-mode output is review candidates
with receipts — the way recovery findings actually feed confirmation — not a
precision/recall score.
"""

from __future__ import annotations

import csv
import io
from dataclasses import dataclass
from datetime import date, datetime
from urllib.request import Request, urlopen

from noesis.ap.checks import duplicates, duplicates_by_amount, overbills, splits, unsupported
from noesis.ap.model import Finding, Record

_DATE_FORMATS = (
    "%Y-%m-%d", "%m/%d/%Y", "%m/%d/%y", "%Y-%m-%dT%H:%M:%S.%f", "%Y-%m-%dT%H:%M:%S",
    "%Y/%m/%d", "%d-%b-%Y", "%m-%d-%Y", "%Y%m%d",
)


@dataclass
class ColumnMap:
    """Which source columns hold which fields ('' / None = absent)."""

    vendor: str
    amount: str
    date: str
    invoice_no: str | None = None
    po_id: str | None = None
    po_amount: str | None = None
    received: str | None = None


def _parse_amount(raw: str) -> float | None:
    s = (raw or "").strip()
    if not s:
        return None
    neg = s.startswith("(") and s.endswith(")")
    s = s.strip("()").replace("$", "").replace(",", "").strip()
    try:
        val = float(s)
    except ValueError:
        return None
    return -val if neg else val


def _parse_date(raw: str) -> date | None:
    s = (raw or "").strip()
    if not s:
        return None
    for fmt in _DATE_FORMATS:
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            continue
    return None


def _aggregate(rows: list[dict], cmap: ColumnMap, keys: tuple[str, ...]) -> list[dict]:
    """Collapse line items into one payment per key group, summing the amount.

    Line-item registers repeat a payment across rows; without this, a multi-line
    invoice with two equal lines would look like a duplicate. Grouping by the
    payment identity (e.g. vendor + invoice + check) makes each row one payment,
    while a genuinely duplicated invoice still appears as two separate check groups.
    """
    groups: dict[tuple, list[dict]] = {}
    for row in rows:
        gk = tuple((row.get(k) or "").strip() for k in keys)
        groups.setdefault(gk, []).append(row)
    out: list[dict] = []
    for grp in groups.values():
        total = sum(_parse_amount(r.get(cmap.amount, "")) or 0.0 for r in grp)
        merged = dict(grp[0])
        merged[cmap.amount] = str(round(total, 2))
        out.append(merged)
    return out


def load_records(
    rows: list[dict], cmap: ColumnMap, *, aggregate_keys: tuple[str, ...] | None = None
) -> tuple[list[Record], dict]:
    """Map source rows to Records; day is an integer offset from the earliest date."""
    line_items = len(rows)
    if aggregate_keys:
        rows = _aggregate(rows, cmap, aggregate_keys)
    staged: list[tuple] = []  # (vendor, amount, date, invoice, po_id, po_amount, received)
    skipped = 0
    for row in rows:
        vendor = (row.get(cmap.vendor) or "").strip()
        amount = _parse_amount(row.get(cmap.amount, ""))
        when = _parse_date(row.get(cmap.date, ""))
        if not vendor or amount is None or when is None or amount <= 0:
            skipped += 1  # skip blanks, non-positive (refunds/reversals), unparseable
            continue
        inv = (row.get(cmap.invoice_no) or "").strip() if cmap.invoice_no else ""
        po_id = (row.get(cmap.po_id) or "").strip() if cmap.po_id else None
        po_amount = _parse_amount(row.get(cmap.po_amount, "")) if cmap.po_amount else None
        received = None
        if cmap.received:
            received = (row.get(cmap.received) or "").strip().lower() in ("y", "yes", "true", "1")
        staged.append((vendor, amount, when, inv, po_id or None, po_amount, received))

    records: list[Record] = []
    if staged:
        origin = min(s[2] for s in staged)
        for i, (vendor, amount, when, inv, po_id, po_amount, received) in enumerate(staged):
            records.append(Record(
                id=i, vendor=vendor, invoice_no=inv, amount=round(amount, 2),
                day=(when - origin).days, po_id=po_id, po_amount=po_amount,
                received=(received if received is not None else True),
            ))
    meta = {
        "line_items_in": line_items,
        "payments": len(rows),
        "loaded": len(records),
        "skipped": skipped,
        "has_invoice_no": bool(cmap.invoice_no),
        "has_po_amount": bool(cmap.po_amount),
        "has_po_id": bool(cmap.po_id),
        "has_received": bool(cmap.received),
        "date_span_days": (max(r.day for r in records) if records else 0),
    }
    return records, meta


def run_audit(records: list[Record], cmap: ColumnMap, *, threshold: float) -> dict:
    """Run only the checks the data supports; name what was skipped and why."""
    findings: list[Finding] = []
    ran: list[str] = []
    skipped: list[str] = []

    if cmap.invoice_no:
        findings += duplicates(records, canonical=True)
        ran.append("DUPLICATE (invoice-keyed)")
    else:
        findings += duplicates_by_amount(records)
        ran.append("DUPLICATE (amount/date, review-grade)")

    findings += splits(records, threshold)
    ran.append("SPLIT")

    if cmap.po_amount:
        findings += overbills(records)
        ran.append("OVERBILL")
    else:
        skipped.append("OVERBILL (no PO amount in source)")

    if cmap.po_id or cmap.received:
        findings += unsupported(records, threshold)
        ran.append("NO_PO / NO_RECEIPT")
    else:
        skipped.append("NO_PO / NO_RECEIPT (no PO or receipt fields in source)")

    at_risk = round(sum(f.amount_at_risk for f in findings), 2)
    return {"findings": findings, "checks_ran": ran, "checks_skipped": skipped, "dollars_at_risk": at_risk}


def fetch_csv(url: str, *, limit_bytes: int = 60_000_000) -> list[dict]:
    """Fetch a CSV from a public URL (e.g. a Socrata resource export)."""
    req = Request(url, headers={"User-Agent": "noesis-ap/0.1"})
    with urlopen(req, timeout=120) as resp:  # noqa: S310 — public open-data endpoint
        raw = resp.read(limit_bytes)
    text = raw.decode("utf-8-sig", errors="replace")
    return list(csv.DictReader(io.StringIO(text)))
