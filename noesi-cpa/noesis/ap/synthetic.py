# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""synthetic — a payment register with a known, injected set of leaks.

Real AP data is confidential, so this generates a clean register and injects the
marquee AP-recovery findings with locked ground truth, the way ``aero`` injects
wear. The injected leaks are deliberately the kind an ERP's own exact controls
miss:

  * **exact duplicates** — the ERP already blocks these; they are the control's
    only real catch, so they anchor the naive baseline.
  * **reformatted duplicates** — same invoice, different formatting; slip past an
    exact-string block.
  * **split payments** — one obligation broken into sub-threshold pieces to dodge
    PO/approval limits.
  * **overbills** — invoice paid above its PO.
  * **unsupported spend** — high-value payments with no PO or no goods receipt.

``truth`` is the set of finding keys, used only to grade.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from noesis.ap.model import Finding, Record

_REFORMATS = (
    "INV-{n:06d}", "INV {n}", "inv{n}", "INV-{n}", "INV_{n:05d}", "  INV{n:04d} ",
)


@dataclass
class APCase:
    records: list[Record]
    truth: set                       # set of Finding.key
    threshold: float = 5000.0        # PO / approval threshold
    po_required: float = 2500.0      # spend above this must carry a PO
    injected: list[Finding] = field(default_factory=list)
    label: str = "ap"


def generate_case(
    n_base: int = 5000,
    n_vendors: int = 200,
    *,
    n_exact_dup: int = 60,
    n_fuzzy_dup: int = 90,
    n_split: int = 40,
    n_overbill: int = 50,
    n_no_po: int = 40,
    n_no_receipt: int = 40,
    threshold: float = 5000.0,
    po_required: float = 5000.0,
    seed: int = 5,
) -> APCase:
    rng = np.random.default_rng(seed)
    vendors = [f"V{v:04d}" for v in range(n_vendors)]
    records: list[Record] = []
    truth: set = set()
    injected: list[Finding] = []
    nid = 0
    seq = 0

    def amount() -> float:
        return round(float(rng.lognormal(6.6, 0.9)), 2)  # ~ $750 median, right-skewed

    def add(**kw) -> Record:
        nonlocal nid
        rec = Record(id=nid, **kw)
        records.append(rec)
        nid += 1
        return rec

    # ---- clean base population -------------------------------------------------
    for _ in range(n_base):
        seq += 1
        v = str(rng.choice(vendors))
        amt = amount()
        has_po = amt >= po_required or rng.random() < 0.6
        add(
            vendor=v,
            invoice_no=f"INV{seq:06d}",
            amount=amt,
            day=int(rng.integers(0, 365)),
            po_id=(f"PO{seq:06d}" if has_po else None),
            po_amount=(round(amt * float(rng.uniform(1.0, 1.15)), 2) if has_po else None),
            received=True,
        )

    base_records = list(records)
    # Disjoint targets so no invoice is cloned both ways (which would merge into one
    # 3-record group and not match the pairwise ground truth).
    dup_targets = rng.choice(base_records, size=n_exact_dup + n_fuzzy_dup, replace=False)
    exact_targets, fuzzy_targets = dup_targets[:n_exact_dup], dup_targets[n_exact_dup:]

    # ---- exact duplicates (the ERP's own catch) --------------------------------
    for orig in exact_targets:
        seq += 1
        clone = add(
            vendor=orig.vendor, invoice_no=orig.invoice_no, amount=orig.amount,
            day=orig.day + int(rng.integers(0, 4)), po_id=orig.po_id,
            po_amount=orig.po_amount, received=orig.received,
        )
        f = Finding("DUPLICATE", (orig.id, clone.id), orig.amount, "exact re-key")
        truth.add(f.key); injected.append(f)

    # ---- reformatted duplicates (slip past exact matching) ---------------------
    for orig in fuzzy_targets:
        n = int(orig.invoice_no[3:])
        reformatted = str(rng.choice(_REFORMATS)).format(n=n)
        clone = add(
            vendor=orig.vendor, invoice_no=reformatted, amount=orig.amount,
            day=orig.day + int(rng.integers(1, 7)), po_id=orig.po_id,
            po_amount=orig.po_amount, received=orig.received,
        )
        f = Finding("DUPLICATE", (orig.id, clone.id), orig.amount, "reformatted invoice")
        truth.add(f.key); injected.append(f)

    # ---- split payments (structuring under the threshold) ----------------------
    for _ in range(n_split):
        v = str(rng.choice(vendors))
        day = int(rng.integers(0, 365))
        k = int(rng.integers(2, 4))
        total = float(rng.uniform(1.05, 1.9)) * threshold
        parts = _split_amount(total, k, threshold, rng)
        ids = []
        for p in parts:
            seq += 1
            ids.append(add(
                vendor=v, invoice_no=f"INV{seq:06d}", amount=round(p, 2),
                day=day, po_id=None, po_amount=None, received=True,
            ).id)
        f = Finding("SPLIT", tuple(ids), 0.0, f"{k} sub-threshold parts, one day")
        truth.add(f.key); injected.append(f)

    # ---- overbills (paid above PO) ---------------------------------------------
    for _ in range(n_overbill):
        seq += 1
        po_amt = amount() + po_required
        amt = round(po_amt * float(rng.uniform(1.12, 1.45)), 2)
        rec = add(
            vendor=str(rng.choice(vendors)), invoice_no=f"INV{seq:06d}", amount=amt,
            day=int(rng.integers(0, 365)), po_id=f"PO{seq:06d}", po_amount=round(po_amt, 2),
            received=True,
        )
        f = Finding("OVERBILL", (rec.id,), round(amt - po_amt, 2), "invoice over PO")
        truth.add(f.key); injected.append(f)

    # ---- unsupported spend: no PO, and no receipt ------------------------------
    for _ in range(n_no_po):
        seq += 1
        amt = round(po_required + amount(), 2)
        rec = add(
            vendor=str(rng.choice(vendors)), invoice_no=f"INV{seq:06d}", amount=amt,
            day=int(rng.integers(0, 365)), po_id=None, po_amount=None, received=True,
        )
        f = Finding("NO_PO", (rec.id,), amt, "high-value payment with no PO")
        truth.add(f.key); injected.append(f)

    for _ in range(n_no_receipt):
        seq += 1
        amt = round(po_required + amount(), 2)
        rec = add(
            vendor=str(rng.choice(vendors)), invoice_no=f"INV{seq:06d}", amount=amt,
            day=int(rng.integers(0, 365)), po_id=f"PO{seq:06d}",
            po_amount=round(amt * 1.05, 2), received=False,
        )
        f = Finding("NO_RECEIPT", (rec.id,), amt, "paid with no goods receipt")
        truth.add(f.key); injected.append(f)

    rng.shuffle(records)
    return APCase(records, truth, threshold, po_required, injected, label="ap")


def _split_amount(total: float, k: int, threshold: float, rng: np.random.Generator) -> list[float]:
    """k positive parts, each strictly under threshold, summing to total."""
    for _ in range(64):
        cuts = np.sort(rng.uniform(0.4, 0.95, size=k))
        parts = cuts / cuts.sum() * total
        if parts.max() < threshold and parts.min() > 0.34 * threshold:
            return [float(p) for p in parts]
    even = total / k
    return [float(min(even, threshold * 0.98))] * k
