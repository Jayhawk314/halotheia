# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""CLI: python -m verticals.law <brief.txt|brief.pdf> [--out PREFIX]

Checks every citation in the document against CourtListener, judges each with the
deterministic aletheia gate, and writes a Certificate of Citation Verification
(.txt + .json) sealed to a hash-chained session ledger.

Set ALETHEIA_COURTLISTENER_TOKEN (free account) to enable quote verification.
"""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
sys.stdout.reconfigure(encoding="utf-8")

from aletheia import Ledger, hash_content
from verticals.law import certificate
from verticals.law.citations import join_pdf_pages
from verticals.law.retrieval import TOKEN_ENV, CourtListener
from verticals.law.standing import check_brief


def _read(path: Path) -> str:
    if path.suffix.lower() == ".pdf":
        try:
            import pypdf
        except ImportError:
            sys.exit("PDF input needs pypdf (pip install pypdf), or supply .txt")
        text = join_pdf_pages(p.extract_text()
                              for p in pypdf.PdfReader(str(path)).pages)
        if len(text.strip()) < 200:
            sys.exit(f"{path.name} looks like a scanned PDF (no text layer). "
                     "OCR it first and pass the .txt.")
        return text
    return path.read_text(encoding="utf-8")


def main() -> None:
    ap = argparse.ArgumentParser(prog="aletheia-law")
    ap.add_argument("brief", type=Path)
    ap.add_argument("--out", default=None, help="output prefix (default: <brief>_citecert)")
    args = ap.parse_args()

    text = _read(args.brief)
    prefix = Path(args.out) if args.out else args.brief.with_name(args.brief.stem + "_citecert")
    ledger_path = prefix.with_suffix(".jsonl")
    if ledger_path.exists():
        ledger_path.unlink()  # each run is a fresh, self-contained session record

    client = CourtListener()
    if not client.token:
        print(f"note: {TOKEN_ENV} not set — existence checks only; "
              "quotes will be marked unchecked.\n")
    ledger = Ledger(ledger_path)
    _, results, overall = check_brief(text, ledger, client)

    cert_text, payload = certificate.build(
        results, overall, ledger, args.brief.name, hash_content(text).split(":", 1)[1])
    txt, js = certificate.write(cert_text, payload, prefix)
    print(cert_text)
    print(f"\nwritten: {txt}  {js}  (ledger: {ledger_path})")


if __name__ == "__main__":
    main()
