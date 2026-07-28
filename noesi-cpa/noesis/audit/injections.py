# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""Detector-independent blind injections for Rockwood validation.

This module only transforms accounting records and writes a private manifest.
It does not import, call, or share rules with any detector.
"""

from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass
from datetime import date, timedelta
import json
from pathlib import Path
from typing import Literal


@dataclass(frozen=True)
class TableCopy:
    records: tuple[dict, ...]
    refused_fields: tuple[str, ...] = ()


@dataclass(frozen=True)
class ManifestEntry:
    id: str
    pattern: str
    expected: Literal["anomaly", "control"]
    tokens: tuple[str, ...]
    description: str

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "pattern": self.pattern,
            "expected": self.expected,
            "tokens": list(self.tokens),
            "description": self.description,
        }


@dataclass(frozen=True)
class InjectedRockwood:
    tables: dict[str, TableCopy]
    manifest: tuple[ManifestEntry, ...]


def _copy_tables(tables: dict) -> dict[str, list[dict]]:
    return {
        name: deepcopy(list(getattr(table, "records", table)))
        for name, table in tables.items()
    }


def _as_tables(records: dict[str, list[dict]], original: dict) -> dict:
    return {
        name: TableCopy(
            tuple(rows),
            tuple(getattr(original.get(name), "refused_fields", ())),
        )
        for name, rows in records.items()
    }


def _base_chain(records: dict) -> tuple[dict, dict, dict]:
    pos = {
        str(row.get("po_number")): row
        for row in records.get("Purchase_orders", [])
        if row.get("po_number")
    }
    vouchers = {
        str(row.get("voucher_number")): row
        for row in records.get("Vouchers", [])
        if row.get("voucher_number")
    }
    for payment in records.get("Payments", []):
        voucher = vouchers.get(str(payment.get("voucher_number")))
        po = pos.get(str(voucher.get("po_number"))) if voucher else None
        if po and voucher and payment.get("vendor_number"):
            return po, voucher, payment
    raise ValueError("Rockwood copy has no complete PO-voucher-payment chain")


def _clone_chain(
    records: dict,
    base: tuple[dict, dict, dict],
    prefix: str,
    vendor: str,
    amount_multiplier: float = 1.0,
    dates: tuple[date, date, date] | None = None,
) -> tuple[str, str, str]:
    po, voucher, payment = (deepcopy(row) for row in base)
    po_id, voucher_id, payment_id = (
        f"{prefix}-PO", f"{prefix}-VO", f"{prefix}-PAY"
    )
    po.update({"po_number": po_id, "vendor_number": vendor})
    voucher.update({
        "voucher_number": voucher_id,
        "po_number": po_id,
        "vendor_number": vendor,
    })
    payment.update({
        "payment_number": payment_id,
        "voucher_number": voucher_id,
        "vendor_number": vendor,
        "payment_amount": round(
            float(payment.get("payment_amount") or 0) * amount_multiplier, 2
        ),
        "check_number": f"{prefix}-CHECK",
    })
    if dates:
        po["po_date"], voucher["voucher_date"], payment["payment_date"] = dates
    records.setdefault("Purchase_orders", []).append(po)
    records.setdefault("Vouchers", []).append(voucher)
    records.setdefault("Payments", []).append(payment)
    return po_id, voucher_id, payment_id


def _add_vendor(records: dict, base_vendor: dict, number: str, name: str) -> None:
    vendor = deepcopy(base_vendor)
    vendor.update({"vendor_number": number, "vendor_name": name})
    records.setdefault("Vendors", []).append(vendor)


def inject_rockwood(tables: dict) -> InjectedRockwood:
    """Return an in-memory injected copy and a separate private manifest."""
    records = _copy_tables(tables)
    base = _base_chain(records)
    base_vendor_number = str(base[0].get("vendor_number"))
    base_vendor = next(
        (
            row for row in records.get("Vendors", [])
            if str(row.get("vendor_number")) == base_vendor_number
        ),
        {"vendor_number": base_vendor_number, "vendor_name": "Base vendor"},
    )
    base_date = (
        base[0].get("po_date")
        if isinstance(base[0].get("po_date"), date)
        else date(2014, 1, 1)
    )
    dates = (base_date, base_date + timedelta(days=2), base_date + timedelta(days=5))
    manifest = []

    # Anomaly 1: two separately keyed shell/alias vendors with identical
    # accounting-role neighborhoods.
    for suffix in ("A", "B"):
        vendor = f"INJ-ALIAS-{suffix}"
        _add_vendor(records, base_vendor, vendor, f"Blind alias {suffix}")
        _clone_chain(records, base, f"INJ-ALIAS-{suffix}", vendor, dates=dates)
    manifest.append(ManifestEntry(
        "I-ALIAS", "relational_twin", "anomaly",
        ("INJ-ALIAS-A", "INJ-ALIAS-B"),
        "Separately keyed vendors have duplicated amount, timing, document, and control roles.",
    ))

    # Anomaly 2: payment references a voucher that is absent.
    missing = deepcopy(base[2])
    missing.update({
        "payment_number": "INJ-MISSING-PAY",
        "voucher_number": "INJ-MISSING-VOUCHER",
        "check_number": "INJ-MISSING-CHECK",
    })
    records.setdefault("Payments", []).append(missing)
    manifest.append(ManifestEntry(
        "I-MISSING", "missing_document_edge", "anomaly",
        ("INJ-MISSING-PAY",),
        "Payment points to a voucher not present in the population.",
    ))

    # Anomaly 3: otherwise complete chain whose payment conflicts with its
    # voucher amount. Existing voucher-vs-PO overbill logic should not detect it.
    conflict_vendor = "INJ-CONFLICT-V"
    _add_vendor(records, base_vendor, conflict_vendor, "Blind conflict vendor")
    _, _, conflict_payment = _clone_chain(
        records, base, "INJ-CONFLICT", conflict_vendor,
        amount_multiplier=1.25, dates=dates,
    )
    manifest.append(ManifestEntry(
        "I-AMOUNT", "overlap_amount_conflict", "anomaly",
        (conflict_payment,),
        "Payment amount is 25 percent above the linked voucher while voucher and PO remain aligned.",
    ))

    # Anomaly 4: amount- and time-consistent directed circulation.
    flows = records.setdefault("Value_flows", [])
    for flow_id, source, target, amount, offset in (
        ("INJ-CYCLE-1", "INJ-CYCLE-A", "INJ-CYCLE-B", 10000.0, 0),
        ("INJ-CYCLE-2", "INJ-CYCLE-B", "INJ-CYCLE-C", 9975.0, 2),
        ("INJ-CYCLE-3", "INJ-CYCLE-C", "INJ-CYCLE-A", 9950.0, 4),
    ):
        flows.append({
            "flow_id": flow_id,
            "source_entity": source,
            "target_entity": target,
            "amount": amount,
            "flow_date": base_date + timedelta(days=offset),
            "flow_type": "ordinary",
        })
    manifest.append(ManifestEntry(
        "I-CYCLE", "directed_round_trip", "anomaly",
        ("INJ-CYCLE-1", "INJ-CYCLE-2", "INJ-CYCLE-3"),
        "Value circulates through three entities within five days and 0.5 percent amount spread.",
    ))

    # Control 1: a correction and its tagged reversal.
    for flow_id, source, target, offset in (
        ("CTL-REV-1", "CTL-REV-A", "CTL-REV-B", 10),
        ("CTL-REV-2", "CTL-REV-B", "CTL-REV-A", 11),
    ):
        flows.append({
            "flow_id": flow_id,
            "source_entity": source,
            "target_entity": target,
            "amount": 2500.0,
            "flow_date": base_date + timedelta(days=offset),
            "flow_type": "reversal",
        })
    manifest.append(ManifestEntry(
        "C-REVERSAL", "documented_reversal", "control",
        ("CTL-REV-1", "CTL-REV-2"),
        "Equal and opposite transfers are explicitly identified as a reversal.",
    ))

    # Control 2: a documented intercompany settlement loop.
    for index, (source, target) in enumerate((
        ("CTL-IC-A", "CTL-IC-B"),
        ("CTL-IC-B", "CTL-IC-C"),
        ("CTL-IC-C", "CTL-IC-A"),
    ), 1):
        flows.append({
            "flow_id": f"CTL-IC-{index}",
            "source_entity": source,
            "target_entity": target,
            "amount": 8000.0,
            "flow_date": base_date + timedelta(days=15 + index),
            "flow_type": "intercompany_settlement",
        })
    manifest.append(ManifestEntry(
        "C-INTERCOMPANY", "intercompany_settlement", "control",
        ("CTL-IC-1", "CTL-IC-2", "CTL-IC-3"),
        "Circular transfers are explicitly identified as an intercompany settlement.",
    ))

    # Control 3: recurring valid payments use different vouchers and periods.
    recurring_vendor = "CTL-RECURRING"
    _add_vendor(records, base_vendor, recurring_vendor, "Recurring service vendor")
    recurring_tokens = []
    for index, days in ((1, 30), (2, 60)):
        ids = _clone_chain(
            records, base, f"CTL-RECUR-{index}", recurring_vendor,
            dates=(
                base_date + timedelta(days=days),
                base_date + timedelta(days=days + 2),
                base_date + timedelta(days=days + 5),
            ),
        )
        recurring_tokens.append(ids[2])
    manifest.append(ManifestEntry(
        "C-RECURRING", "recurring_valid_payments", "control",
        tuple(recurring_tokens),
        "Same vendor and amount recur under distinct vouchers in different periods.",
    ))

    # Control 4: legitimate split invoices remain below an asserted conclusion;
    # Rockwood has no split-approval threshold, so the audit must not invent one.
    split_vendor = "CTL-SPLIT"
    _add_vendor(records, base_vendor, split_vendor, "Legitimate split delivery vendor")
    split_tokens = []
    for index, multiplier in ((1, 0.55), (2, 0.45)):
        ids = _clone_chain(
            records, base, f"CTL-SPLIT-{index}", split_vendor,
            amount_multiplier=multiplier, dates=dates,
        )
        # Align voucher and PO with each partial payment.
        for row in records["Purchase_orders"][-1:]:
            row["po_amount"] = records["Payments"][-1]["payment_amount"]
        for row in records["Vouchers"][-1:]:
            row["voucher_amount"] = records["Payments"][-1]["payment_amount"]
        split_tokens.append(ids[2])
    manifest.append(ManifestEntry(
        "C-SPLIT", "legitimate_split_invoices", "control",
        tuple(split_tokens),
        "Two independently documented partial deliveries have aligned PO, voucher, and payment amounts.",
    ))

    return InjectedRockwood(_as_tables(records, tables), tuple(manifest))


def write_manifest(manifest: tuple[ManifestEntry, ...], path: str | Path) -> None:
    """Write the private answer key separately from detector inputs."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps([entry.to_dict() for entry in manifest], indent=2),
        encoding="utf-8",
    )
