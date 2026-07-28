# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""gl — ingest a real client general ledger / trial balance CSV and audit it.

Real books do not arrive in a fixture schema: column names vary (Account / Acct /
GL Account No.), amounts come as a signed column or separate Debit/Credit, dates
in a dozen formats. This adapter **detects** the columns, normalizes to a
canonical ledger line, and — critically — reports **coverage and refusal**: which
procedures the data supports and which it cannot, rather than raising ``KeyError``
or faking a check. It never invents a field it wasn't given.

Procedures it runs when the data supports them, each a canonical SeamVerdict:

* **Ledger foots** — signed amounts sum to zero (debits == credits). A residual
  is a CLASH.
* **Journal entries balance** — each entry's lines net to zero (needs an entry id
  + debit/credit or signed amount).
* **Journal-entry risk** — SAS 99 / AU-C 240 red flags (round-dollar, weekend,
  manual source, near period-end, generic memo, blank user, posts to a sensitive
  account). Advisory TENSION, surfaced for review.
* **Benford** — first-digit conformity of amounts. Advisory.

    python -m noesis.audit.gl --file client_gl.csv [--fye 2023-12-31]
    python -m noesis.audit.gl --file tb.csv --account Acct --debit DR --credit CR
"""

from __future__ import annotations

import argparse
import csv
import re
from collections import defaultdict
from dataclasses import dataclass, fields as _dc_fields
from datetime import date, datetime

from noesis.audit.modules import benford_first_digit
from noesis.seam.verdict import SeamVerdict

_DOMAIN = "client_gl"

# Canonical field -> header synonyms (matched on alphanumeric-normalized text).
_SYNONYMS: dict[str, list[str]] = {
    "account": ["account", "acct", "gl account", "glaccount", "account number",
                "account no", "acct no", "account_number", "gl account number", "accountid",
                "gl account no", "gl acct no", "gl acct", "gl acct number", "account num",
                "acct num", "account code", "gl code", "account #", "acct #"],
    "description": ["description", "account name", "acct name", "account description", "acctdesc"],
    "date": ["date", "gl date", "posting date", "post date", "entry date", "effective date",
             "transaction date", "trans date", "je date", "doc date"],
    "debit": ["debit", "dr", "debit amount", "dr amount", "debits", "debitamount"],
    "credit": ["credit", "cr", "credit amount", "cr amount", "credits", "creditamount"],
    "amount": ["amount", "net", "net amount", "signed amount", "balance",
               "ending balance", "end balance", "amountusd"],
    "je_no": ["je", "je no", "je number", "journal", "journal no", "journal number",
              "journal entry", "journal id", "je id", "entry", "entry number", "entry no",
              "document", "document number", "document no", "doc", "doc no", "doc num",
              "reference", "ref", "voucher", "voucher no", "voucher number", "batch",
              "batch no", "transaction id", "trans id"],
    "memo": ["memo", "narrative", "comment", "comments", "note", "notes",
             "line description", "detail", "particulars"],
    "user": ["user", "created by", "createdby", "prepared by", "entered by",
             "posted by", "operator"],
    "source": ["source", "source code", "journal source", "origin", "je type", "source type"],
}
_NORM_SYN = {f: {re.sub(r"[^a-z0-9]", "", s) for s in syns} for f, syns in _SYNONYMS.items()}

# A source only reads as "manual" when it says so — subledger codes (AR/AP/GL)
# are routine, not manual, so they don't trip the risk flag.
_MANUAL_SOURCE = re.compile(r"manual|man\b|topside|top.?side|adjust|adj\b", re.I)
_BENFORD_MIN_N = 50   # first-digit conformity is meaningless on a tiny sample
_GENERIC_MEMO = {"", "adjustment", "adj", "reclass", "misc", "to correct", "per management", "je", "entry"}
_SENSITIVE = re.compile(
    r"revenue|sales|equity|retained|reserve|allowance|deferred|suspense|inter.?company|goodwill|impair",
    re.I)

_DATE_FORMATS = ("%Y-%m-%d", "%m/%d/%Y", "%m/%d/%y", "%Y/%m/%d", "%d-%b-%Y",
                 "%m-%d-%Y", "%Y%m%d", "%d/%m/%Y")


@dataclass
class GLMap:
    """Which source columns hold which canonical field ('' / None = absent)."""
    account: str | None = None
    description: str | None = None
    date: str | None = None
    debit: str | None = None
    credit: str | None = None
    amount: str | None = None
    je_no: str | None = None
    memo: str | None = None
    user: str | None = None
    source: str | None = None


def detect_columns(headers: list[str]) -> GLMap:
    """Best-effort map from real headers to canonical fields (alnum-normalized)."""
    gmap = GLMap()
    used: set[str] = set()
    for field in _NORM_SYN:  # deterministic field order
        for h in headers:
            if h in used:
                continue
            if re.sub(r"[^a-z0-9]", "", (h or "").lower()) in _NORM_SYN[field]:
                setattr(gmap, field, h)
                used.add(h)
                break
    return gmap


def merge_map(detected: GLMap, override: GLMap | None) -> GLMap:
    if not override:
        return detected
    merged = GLMap(**{f.name: getattr(detected, f.name) for f in _dc_fields(detected)})
    for f in _dc_fields(override):
        v = getattr(override, f.name)
        if v:
            setattr(merged, f.name, v)
    return merged


def _num(raw: str | None) -> float | None:
    s = (raw or "").strip()
    if not s:
        return None
    neg = s.startswith("(") and s.endswith(")")
    s = s.strip("()").replace("$", "").replace(",", "").strip()
    if s in ("", "-", "."):
        return None
    try:
        v = float(s)
    except ValueError:
        return None
    return -v if neg else v


def _parse_date(raw: str | None) -> date | None:
    s = (raw or "").strip()
    if not s:
        return None
    for fmt in _DATE_FORMATS:
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            continue
    return None


def load_gl(rows: list[dict], gmap: GLMap) -> tuple[list[dict], dict]:
    """Normalize raw rows to canonical ledger lines; report what was found."""
    has_dc = bool(gmap.debit or gmap.credit)
    has_amt = bool(gmap.amount)
    records: list[dict] = []
    skipped = 0
    for r in rows:
        debit = _num(r.get(gmap.debit)) if gmap.debit else None
        credit = _num(r.get(gmap.credit)) if gmap.credit else None
        if has_dc:
            amount = (debit or 0.0) - (credit or 0.0)
        elif has_amt:
            amount = _num(r.get(gmap.amount))
        else:
            amount = None
        if amount is None:
            skipped += 1
            continue
        records.append({
            "account": (r.get(gmap.account) or "").strip() if gmap.account else "",
            "description": (r.get(gmap.description) or "").strip() if gmap.description else "",
            "date": _parse_date(r.get(gmap.date)) if gmap.date else None,
            "amount": round(amount, 2),
            "debit": debit, "credit": credit,
            "je_no": (r.get(gmap.je_no) or "").strip() if gmap.je_no else "",
            "memo": (r.get(gmap.memo) or "").strip() if gmap.memo else "",
            "user": (r.get(gmap.user) or "").strip() if gmap.user else "",
            "source": (r.get(gmap.source) or "").strip() if gmap.source else "",
            "source_row": r.get("__noesis_source_row__"),
            "source_hash": r.get("__noesis_source_hash__"),
        })
    kind = "journal_entries" if gmap.date else "trial_balance"
    meta = {
        "kind": kind,
        "rows_in": len(rows),
        "loaded": len(records),
        "skipped": skipped,
        "columns_detected": {f.name: getattr(gmap, f.name) for f in _dc_fields(gmap)
                             if getattr(gmap, f.name)},
        "has_amount": has_amt or has_dc,
        "has_debit_credit": has_dc,
        "has_date": bool(gmap.date),
        "has_je_no": bool(gmap.je_no),
        "has_user": bool(gmap.user),
        "has_memo": bool(gmap.memo),
        "has_source": bool(gmap.source),
    }
    return records, meta


def _verdict(key, verdict, policy, sources, score, reason, evidence) -> SeamVerdict:
    return SeamVerdict(domain=_DOMAIN, key=key, verdict=verdict, policy=policy,
                       sources=sources, score=score, reason=reason, evidence=evidence)


def _je_risk(records: list[dict], meta: dict, fye: date | None, floor: int = 3) -> list[SeamVerdict]:
    groups: dict[str, list[dict]] = defaultdict(list)
    for i, r in enumerate(records):
        groups[r["je_no"] or f"row:{i}"].append(r)
    out: list[SeamVerdict] = []
    for je, lines in groups.items():
        total = round(sum(line["amount"] for line in lines), 2)
        gross = round(sum(abs(line["amount"]) for line in lines), 2)
        d = next((line["date"] for line in lines if line["date"]), None)
        flags = []
        if gross and gross % 1000 == 0:
            flags.append("round-dollar")
        if d and d.weekday() >= 5:
            flags.append("weekend")
        if meta["has_source"] and any(_MANUAL_SOURCE.search(line["source"]) for line in lines):
            flags.append("manual-source")
        if fye and d and abs((fye - d).days) <= 5:
            flags.append("near-period-end")
        if meta["has_memo"] and any(line["memo"].strip().lower() in _GENERIC_MEMO for line in lines):
            flags.append("generic-memo")
        if meta["has_user"] and any(not line["user"] for line in lines):
            flags.append("blank-user")
        if any(_SENSITIVE.search(line["account"] + " " + line["description"]) for line in lines):
            flags.append("sensitive-account")
        if len(flags) >= floor:
            out.append(_verdict(
                ("je_risk", je), "TENSION", "gl.je_risk_v1",
                ("journal_entry", "fraud_risk_profile"), round(gross, 2),
                f"JE {je} risk flags ({len(flags)}): {', '.join(flags)} — surfaced for review",
                {"je_no": je, "flags": flags, "amount": gross, "lines": len(lines),
                 "parameters": {"risk_floor": floor}}))
    return out


def analyze(records: list[dict], meta: dict, *, fye: date | None = None) -> dict:
    """Run every procedure the ingested data supports; refuse the rest."""
    verdicts: list[SeamVerdict] = []
    ran: list[str] = []
    refused: list[dict] = []

    # Ledger foots (debits == credits).
    total = round(sum(r["amount"] for r in records), 2)
    ran.append("ledger foots")
    if abs(total) > 1.0:
        verdicts.append(_verdict(
            ("ledger", "foots"), "CLASH", "gl.foots_v1", ("debits", "credits"),
            abs(total), f"ledger does not foot: net ${total:,.2f} (debits != credits)",
            {"residual": total, "lines": len(records),
             "parameters": {"kind": meta["kind"], "tolerance": 1.0}}))

    # Each journal entry balances.
    if meta["has_je_no"] and meta["kind"] == "journal_entries":
        by_je: dict[str, float] = defaultdict(float)
        for r in records:
            by_je[r["je_no"]] += r["amount"]
        ran.append("journal entries balance")
        for je, net in by_je.items():
            if je and abs(round(net, 2)) > 1.0:
                verdicts.append(_verdict(
                    ("je_balance", je), "CLASH", "gl.je_balance_v1", ("debits", "credits"),
                    abs(round(net, 2)), f"JE {je} out of balance by ${net:,.2f}",
                    {"je_no": je, "net": round(net, 2)}))
    else:
        refused.append({"check": "journal entries balance",
                        "reason": "no entry-id column, or not a transaction-level file"})

    # Journal-entry risk (needs dates to be meaningful).
    if meta["has_date"]:
        verdicts += _je_risk(records, meta, fye)
        ran.append("journal-entry risk")
    else:
        refused.append({"check": "journal-entry risk",
                        "reason": "no date column — risk flags need posting dates"})

    # Benford on amounts (only meaningful on a reasonable sample).
    b = benford_first_digit({"journal_entries": [{"amount": r["amount"]} for r in records]})
    if b["mad"] is not None and b["n"] >= _BENFORD_MIN_N:
        ran.append("Benford")
        advisory = b["mad"] >= 0.015
        verdicts.append(_verdict(
            ("benford", "first_digit"), "TENSION" if advisory else "AGREE",
            "gl.benford_first_digit_v1", ("population", "benford_1938"), round(b["mad"], 6),
            f"first-digit MAD {b['mad']:.4f}: {'nonconformity — advisory' if advisory else 'within tolerance'} "
            "(population-shape signal, not evidence of fraud)",
            {"n": b["n"], "mad": round(b["mad"], 6), "parameters": {"marginal_band": 0.015}}))
    else:
        refused.append({"check": "Benford",
                        "reason": f"only {b['n']} amounts; first-digit test needs >= {_BENFORD_MIN_N}"})

    return {"verdicts": verdicts, "checks_ran": ran, "checks_refused": refused,
            "foots": abs(total) <= 1.0, "residual": total}


def ingest_file(path: str, override: GLMap | None = None, *, fye: date | None = None) -> dict:
    """Read a client GL/TB CSV, detect columns, and audit it with coverage/refusal."""
    with open(path, encoding="utf-8-sig", errors="replace", newline="") as fh:
        rows = list(csv.DictReader(fh))
    headers = list(rows[0].keys()) if rows else []
    gmap = merge_map(detect_columns(headers), override)
    if not (gmap.amount or gmap.debit or gmap.credit):
        return {"error": "no amount / debit / credit column detected — cannot audit",
                "headers": headers, "detected": {}}
    from noesis.audit.structural import content_hash, run_gl_structural_audit
    for source_row, raw in enumerate(rows, 2):
        raw["__noesis_source_hash__"] = content_hash(raw)
        raw["__noesis_source_row__"] = source_row
    records, meta = load_gl(rows, gmap)
    result = analyze(records, meta, fye=fye)
    source_name = path.replace("\\", "/").rsplit("/", 1)[-1]
    structural = run_gl_structural_audit(records, meta, source_name)
    result["verdicts"].extend(structural["findings"])
    result["checks_ran"].append("structural account-role twins")
    result["checks_refused"].extend({
        "check": refusal["procedure"],
        "reason": refusal["reason"],
    } for refusal in structural["refusals"])
    result["structural_coherence"] = {
        "finding_count": len(structural["findings"]),
        "graph_stats": structural["graph_stats"],
        "routing": structural["routing"],
        "refusals": structural["refusals"],
    }
    return {"meta": meta, **result}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m noesis.audit.gl", description=__doc__)
    ap.add_argument("--file", required=True, help="client GL or trial-balance CSV")
    ap.add_argument("--fye", help="fiscal year end YYYY-MM-DD (enables near-period-end)")
    for col in ("account", "description", "date", "debit", "credit", "amount",
                "je-no", "memo", "user", "source"):
        ap.add_argument(f"--{col}", help=f"override the {col} column name")
    args = ap.parse_args(argv)

    override = GLMap(**{
        "account": args.account, "description": args.description, "date": args.date,
        "debit": args.debit, "credit": args.credit, "amount": args.amount,
        "je_no": getattr(args, "je_no"), "memo": args.memo, "user": args.user, "source": args.source,
    })
    fye = _parse_date(args.fye) if args.fye else None
    r = ingest_file(args.file, override, fye=fye)
    if "error" in r:
        print(f"cannot ingest: {r['error']}")  # noqa: T201
        print(f"  headers seen: {r['headers']}")  # noqa: T201
        return 2

    m = r["meta"]
    print(f"ingested {args.file}: {m['loaded']} of {m['rows_in']} lines  ({m['kind']})")  # noqa: T201
    print(f"columns detected: {m['columns_detected']}")  # noqa: T201
    foots = "YES" if r["foots"] else "NO (residual $%.2f)" % r["residual"]
    print(f"ledger foots: {foots}")  # noqa: T201
    print("checks ran   :", ", ".join(r["checks_ran"]))  # noqa: T201
    for c in r["checks_refused"]:
        print(f"  REFUSED {c['check']}: {c['reason']}")  # noqa: T201
    by_v: dict[str, int] = {}
    for v in r["verdicts"]:
        by_v[v.verdict] = by_v.get(v.verdict, 0) + 1
    print(f"verdicts: {by_v}  ({len(r['verdicts'])} sealed receipts)")  # noqa: T201
    for v in r["verdicts"][:12]:
        s = "" if v.score is None else f"  ${v.score:,.2f}"
        print(f"  {v.verdict:<8}{s}  {v.reason}")  # noqa: T201
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
