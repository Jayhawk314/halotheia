# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""checks — the AP-recovery detectors, and the naive ERP-style control.

Each detector reads the register and yields ``Finding``s. ``recover`` runs the
full seam-aware pass; ``naive_controls`` runs what an ERP already does — block an
exact re-key of an invoice, and reconcile totals (which by construction finds no
per-line exception). The gap between the two, in dollars, is the recovery.
"""

from __future__ import annotations

from collections import defaultdict

from noesis.ap.model import Finding, Record, canonical_invoice


def duplicates(records: list[Record], *, canonical: bool = True) -> list[Finding]:
    """Same vendor + same invoice identity + same amount, paid more than once."""
    groups: dict[tuple, list[Record]] = defaultdict(list)
    for r in records:
        inv = canonical_invoice(r.invoice_no) if canonical else r.invoice_no
        groups[(r.vendor, inv, round(r.amount, 2))].append(r)
    out: list[Finding] = []
    for group in groups.values():
        if len(group) < 2:
            continue
        ids = tuple(r.id for r in group)
        extra = group[0].amount * (len(group) - 1)  # every copy after the first is recoverable
        how = "reformatted or re-keyed" if canonical else "exact re-key"
        out.append(Finding("DUPLICATE", ids, round(extra, 2), how))
    return out


def duplicates_by_amount(records: list[Record], *, window: int = 14) -> list[Finding]:
    """Review-grade: same vendor + same amount paid within a short window.

    Used only when the register has no document/invoice number to key on. Lower
    precision than invoice-keyed matching (recurring bills look alike), so these
    are explicitly candidates for confirmation, not conclusions.
    """
    by_va: dict[tuple, list[Record]] = defaultdict(list)
    for r in records:
        by_va[(r.vendor, round(r.amount, 2))].append(r)
    out: list[Finding] = []
    for group in by_va.values():
        if len(group) < 2:
            continue
        ordered = sorted(group, key=lambda r: r.day)
        cluster = [ordered[0]]
        for r in ordered[1:]:
            if r.day - cluster[-1].day <= window:
                cluster.append(r)
            else:
                if len(cluster) >= 2:
                    out.append(_amount_dup(cluster))
                cluster = [r]
        if len(cluster) >= 2:
            out.append(_amount_dup(cluster))
    return out


def _amount_dup(cluster: list[Record]) -> Finding:
    ids = tuple(r.id for r in cluster)
    extra = round(cluster[0].amount * (len(cluster) - 1), 2)
    return Finding("DUPLICATE", ids, extra, "same vendor/amount within window (review)")


def splits(records: list[Record], threshold: float) -> list[Finding]:
    """Same vendor, same day, multiple sub-threshold invoices summing over it."""
    by_day: dict[tuple, list[Record]] = defaultdict(list)
    for r in records:
        by_day[(r.vendor, r.day)].append(r)
    out: list[Finding] = []
    for group in by_day.values():
        # Structuring: a few pieces each materially under the limit, together over it.
        subs = [r for r in group if 0.34 * threshold <= r.amount < threshold]
        total = sum(r.amount for r in subs)
        if 2 <= len(subs) <= 3 and threshold <= total <= 2 * threshold:
            out.append(Finding("SPLIT", tuple(r.id for r in subs), 0.0, "threshold structuring"))
    return out


def overbills(records: list[Record], *, tol: float = 0.02) -> list[Finding]:
    """Invoice paid above its purchase order beyond tolerance."""
    out: list[Finding] = []
    for r in records:
        if r.po_amount is not None and r.amount > r.po_amount * (1 + tol):
            out.append(Finding("OVERBILL", (r.id,), round(r.amount - r.po_amount, 2), "over PO"))
    return out


def unsupported(records: list[Record], po_required: float) -> list[Finding]:
    """High-value spend with no PO (NO_PO) or no goods receipt (NO_RECEIPT) — orphans."""
    out: list[Finding] = []
    for r in records:
        if r.amount < po_required:
            continue
        if r.po_id is None:
            out.append(Finding("NO_PO", (r.id,), round(r.amount, 2), "no PO"))
        elif not r.received:
            out.append(Finding("NO_RECEIPT", (r.id,), round(r.amount, 2), "no goods receipt"))
    return out


def recover(records: list[Record], *, threshold: float, po_required: float) -> list[Finding]:
    """The full seam-aware recovery pass."""
    return (
        duplicates(records, canonical=True)
        + splits(records, threshold)
        + overbills(records)
        + unsupported(records, po_required)
    )


def naive_controls(records: list[Record], **_: object) -> list[Finding]:
    """What the ERP already does: block exact invoice re-keys; totals still tie."""
    return duplicates(records, canonical=False)
