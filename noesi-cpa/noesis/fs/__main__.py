# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""Live forensic screen on real SEC EDGAR data.

    python -m noesis.fs --ticker ENRN --fy 2000
    python -m noesis.fs --cik 320193 --fy 2022

Pulls as-reported (pre-restatement) financials for year t and t-1 straight from
EDGAR's XBRL company-facts API, runs the Beneish and Altman screens, prints the
canonical seam verdicts, and appends the sealed receipts to
``state/fs_receipts.jsonl``. Missing line items produce an honest ORPHAN refusal,
not a fabricated score. This needs network access to ``data.sec.gov``.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from noesis.fs.edgar import pull, ticker_to_cik
from noesis.fs.verdicts import screen

_RECEIPTS = Path("state/fs_receipts.jsonl")


def run(*, cik: int, fy: int, name: str) -> list:
    t, p = pull(cik, fy)
    return screen(name, fy, t, p)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m noesis.fs", description=__doc__)
    src = ap.add_mutually_exclusive_group(required=True)
    src.add_argument("--ticker", help="stock ticker (resolved to CIK via SEC)")
    src.add_argument("--cik", type=int, help="SEC CIK number")
    ap.add_argument("--fy", type=int, required=True, help="fiscal year (t); t-1 is pulled too")
    ap.add_argument("--no-write", action="store_true", help="do not append receipts")
    args = ap.parse_args(argv)

    cik = args.cik if args.cik is not None else ticker_to_cik(args.ticker)
    name = args.ticker.upper() if args.ticker else f"CIK{cik}"

    try:
        verdicts = run(cik=cik, fy=args.fy, name=name)
    except Exception as exc:  # noqa: BLE001 — surface any pull/parse failure honestly
        print(f"could not screen {name} FY{args.fy}: {exc}")  # noqa: T201
        return 2

    print(f"forensic screen: {name} FY{args.fy} (as-reported EDGAR XBRL)")  # noqa: T201
    for v in verdicts:
        head = f"  {v.key[2]:<8} {v.verdict:<8}"
        score = "" if v.score is None else f" score={v.score}"
        print(f"{head}{score}  {v.reason}")  # noqa: T201
        print(f"    receipt {v.receipt_id[:16]}...")  # noqa: T201

    if not args.no_write:
        _RECEIPTS.parent.mkdir(exist_ok=True)
        with _RECEIPTS.open("a", encoding="utf-8") as fh:
            for v in verdicts:
                fh.write(json.dumps(v.to_dict(), ensure_ascii=False) + "\n")
        print(f"receipts appended to {_RECEIPTS}")  # noqa: T201

    print("\nForensic models flag firms for scrutiny; they do not convict. "  # noqa: T201
          "A refusal (ORPHAN) means the data was insufficient, not that the firm is clean.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
