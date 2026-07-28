# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""The Certificate of Citation Verification — the deliverable.

Not a report about the brief; a sealed record of what was actually checked, with the
scope stated on its face so VERIFIED can never be read as "good law" or "supports the
argument". Text for humans and courts; JSON for machines; both quote the ledger's
hash-chain head so the certificate is bound to a specific, tamper-evident record.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

BADGE = {"agree": "VERIFIED", "hollow": "HOLLOW", "orphan": "UNGROUNDED",
         "not_assessed": "NOT ASSESSED", "reject": "CONTRADICTED"}

SCOPE = """\
SCOPE AND LIMITS OF THIS CERTIFICATE
This certificate is produced by a deterministic checker; no generative model takes
part in any verification step. It certifies, for each authority listed, ONLY:
  (a) whether an opinion exists in the CourtListener database (Free Law Project)
      under the citation given, and whether its case name agrees with the name used
      in the document; and
  (b) where opinion text was retrieved, whether quoted passages appear in that text.
It does NOT certify that any authority supports the proposition for which it is
cited, that it remains good law, or anything about sources outside the database
searched. NOT ASSESSED means "could not be verified as cited here", which includes
database coverage gaps; it is a demand for human attention, not a finding of
nonexistence. Reading the law remains the filer's professional responsibility."""


def _action(result) -> str:
    if any(check.ok is False for check in result.quote_checks):
        return 'Correct or remove the quotation that was not found in the opinion.'
    if result.lookup.found and result.name_match is False:
        return 'Correct the case name or citation; the citation resolves to another case.'
    if result.lookup.found and result.name_match is None:
        return 'Open the resolved opinion and confirm the case name manually.'
    if not result.lookup.found:
        return 'Correct the citation or retrieve the authority from another source.'
    if any(check.ok is None for check in result.quote_checks):
        return 'Retrieve the opinion text and check the quotation manually.'
    return 'No citation-standing action required.'


def build(results, overall, ledger, source_name: str, source_sha: str) -> tuple[str, dict]:
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    n_events = sum(1 for line in Path(ledger.path).read_text(encoding="utf-8").splitlines()
                   if line.strip())

    lines = [
        "CERTIFICATE OF CITATION VERIFICATION",
        "prepared by aletheia-law v0.1 (free, open, deterministic)",
        "",
        f"Document:  {source_name}",
        f"           sha256:{source_sha}",
        f"Checked:   {now} against CourtListener (Free Law Project)",
        "",
        "AUTHORITIES",
    ]
    counts: dict[str, int] = {}
    for r in results:
        counts[r.status] = counts.get(r.status, 0) + 1
        name = r.authority.case_name or "(case name not parseable in document)"
        lines.append(f"  [{BADGE[r.status]:>12}] {name}, {r.authority.cites[0]}")
        if r.lookup.found and r.name_match is False:
            lines.append(f"                 !! citation resolves to a DIFFERENT case: "
                         f"{r.lookup.case_name} ({r.lookup.date or 'n.d.'})")
        elif r.lookup.found and r.name_match is None:
            hits = f"; {r.lookup.note}" if r.lookup.note else ""
            lines.append(f"                 ?? resolution UNCONFIRMED — database returns "
                         f"{r.lookup.case_name} ({r.lookup.date or 'n.d.'}){hits}; "
                         "name agreement could not be checked — confirm manually")
        elif r.lookup.found:
            hits = f" ({r.lookup.note})" if r.lookup.note else ""
            lines.append(f"                 resolves to: {r.lookup.case_name} "
                         f"({r.lookup.date or 'n.d.'}) {r.lookup.url}{hits}")
        else:
            note = f" ({r.lookup.note})" if r.lookup.note else ""
            lines.append(f"                 no opinion found under this citation{note}")
        for q in r.quote_checks:
            mark = {True: "quote OK", False: "QUOTE NOT FOUND", None: "quote unchecked"}[q.ok]
            lines.append(f"                 [{mark}] \"{q.quote[:70]}...\" — {q.why}")

    lines += ["", "SUMMARY"]
    for status in ("agree", "not_assessed", "reject", "hollow", "orphan"):
        if counts.get(status):
            lines.append(f"  {BADGE[status]:>12}: {counts[status]}")
    review = [(result, _action(result)) for result in results
              if result.status != 'agree']
    if review:
        lines += ['', 'REVIEW QUEUE (filing work that remains)']
        for result, action in review:
            name = result.authority.case_name or result.authority.cites[0]
            lines.append(f'  - {name}: {action}')
    if overall:
        lines += ["", f"STANDING OF THE DOCUMENT AS A WHOLE: {BADGE[overall.status]}",
                  f"  {overall.plain()}"]
    lines += ["", SCOPE, "",
              "LEDGER (tamper-evident, hash-chained; every event above is reproducible)",
              f"  file: {ledger.path}   events: {n_events}",
              f"  chain head: {ledger.chain_head()}"]

    payload = {
        "tool": "aletheia-law/0.1", "checked_at": now,
        "document": {"name": source_name, "sha256": source_sha},
        "database": "courtlistener",
        "authorities": [{
            "cites": list(r.authority.cites),
            "case_name_in_document": r.authority.case_name,
            "status": r.status,
            "resolved": {"found": r.lookup.found, "case_name": r.lookup.case_name,
                         "url": r.lookup.url, "date": r.lookup.date,
                         "note": r.lookup.note},
            "name_match": r.name_match,
            "quotes": [{"quote": q.quote, "ok": q.ok, "why": q.why}
                       for q in r.quote_checks],
        } for r in results],
        "overall_status": overall.status if overall else None,
        "ledger": {"file": str(ledger.path), "events": n_events,
                   "chain_head": ledger.chain_head()},
        "scope": SCOPE,
    }
    return "\n".join(lines), payload


def write(text: str, payload: dict, out_prefix: str | Path) -> tuple[Path, Path]:
    out_prefix = Path(out_prefix)
    txt, js = out_prefix.with_suffix(".txt"), out_prefix.with_suffix(".json")
    txt.write_text(text, encoding="utf-8")
    js.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    return txt, js
