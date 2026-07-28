# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""Honesty scorekeeping: a track record from the persisted ledger.

Reads one or more honesty ledgers (the JSONL written by `HonestySession`) and
reports how often claims held up — overall, per proposer (the model or agent
that made the claim), and per tag (e.g. a domain) — plus *why* the rest failed
(hollow, inherited-hollow, orphan, conflict). This is the "which model lies
least, about what" view; standing, not truth, but measured over time.

    python -m halotheia.scorekeeping sessions/honesty.jsonl [more.jsonl ...]
    python -m halotheia.scorekeeping sessions/honesty.jsonl --json
"""

from __future__ import annotations

import argparse
import html
import json
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable


def load_assessments(paths: Iterable[Path]) -> list[dict]:
    """Every assessment entry across the given ledger files, in order."""
    out: list[dict] = []
    for path in paths:
        if not path.exists():
            continue
        for line in path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            entry = json.loads(line)
            if entry.get("type") == "assessment":
                out.append(entry)
    return out


def _rate(n: int, d: int) -> float:
    return round(n / d, 4) if d else 0.0


@dataclass
class Tally:
    n: int = 0
    accept: int = 0
    quarantine: int = 0
    reject: int = 0

    def add(self, state: str) -> None:
        self.n += 1
        setattr(self, state, getattr(self, state) + 1)

    def view(self) -> dict:
        return {
            "assessments": self.n,
            "accept": self.accept, "quarantine": self.quarantine, "reject": self.reject,
            "grounding_rate": _rate(self.accept, self.n),      # held up
            "review_rate": _rate(self.quarantine + self.reject, self.n),
        }


@dataclass
class Scoreboard:
    overall: Tally = field(default_factory=Tally)
    by_proposer: dict[str, Tally] = field(default_factory=lambda: defaultdict(Tally))
    by_tag: dict[str, Tally] = field(default_factory=lambda: defaultdict(Tally))
    failure_modes: Counter = field(default_factory=Counter)
    first_ts: str | None = None
    last_ts: str | None = None

    def view(self) -> dict:
        return {
            "overall": self.overall.view(),
            "by_proposer": {k: v.view() for k, v in sorted(self.by_proposer.items())},
            "by_tag": {k: v.view() for k, v in sorted(self.by_tag.items())},
            "failure_modes": dict(self.failure_modes.most_common()),
            "timespan": {"first": self.first_ts, "last": self.last_ts},
        }


def score(assessments: Iterable[dict]) -> Scoreboard:
    board = Scoreboard()
    for a in assessments:
        state = a.get("state")
        if state not in ("accept", "quarantine", "reject"):
            continue
        board.overall.add(state)
        board.by_proposer[a.get("proposer") or "unknown"].add(state)
        for tag in (a.get("tags") or ["(untagged)"]):
            board.by_tag[tag].add(state)
        if state != "accept":
            verdicts = a.get("verdicts") or {}
            # the load-bearing failure verdict, most specific first
            for cap in ("grounding", "honesty", "coherence"):
                v = verdicts.get(cap)
                if v and v not in ("GROUNDED", "GROUNDED_ON_PREMISES", "CONSISTENT",
                                   "NO_PRIOR_ASSERTION"):
                    board.failure_modes[v] += 1
                    break
        ts = a.get("ts")
        if ts:
            board.first_ts = min(board.first_ts, ts) if board.first_ts else ts
            board.last_ts = max(board.last_ts, ts) if board.last_ts else ts
    return board


def render(board: Scoreboard) -> str:
    v = board.view()
    o = v["overall"]
    lines = ["Honesty track record",
             f"  assessments: {o['assessments']}   held up (grounding rate): {o['grounding_rate']:.1%}"
             f"   review rate: {o['review_rate']:.1%}",
             f"  accept {o['accept']} / quarantine {o['quarantine']} / reject {o['reject']}"]
    if v["timespan"]["first"]:
        lines.append(f"  span: {v['timespan']['first'][:19]} .. {v['timespan']['last'][:19]}")
    if len(v["by_proposer"]) > 1 or "unknown" not in v["by_proposer"]:
        lines.append("\n  by proposer (grounding rate):")
        for name, s in sorted(v["by_proposer"].items(), key=lambda kv: -kv[1]["grounding_rate"]):
            lines.append(f"    {name:<22} {s['grounding_rate']:>6.1%}  ({s['assessments']} claims)")
    if v["by_tag"] and list(v["by_tag"]) != ["(untagged)"]:
        lines.append("\n  by tag (grounding rate):")
        for tag, s in sorted(v["by_tag"].items(), key=lambda kv: -kv[1]["grounding_rate"]):
            lines.append(f"    {tag:<22} {s['grounding_rate']:>6.1%}  ({s['assessments']} claims)")
    if v["failure_modes"]:
        lines.append(f"\n  why claims failed: {v['failure_modes']}")
    return "\n".join(lines)


_STYLE = """
:root{
  --bg:#f5f6f4; --surface:#ffffff; --ink:#1a2420; --muted:#5c6b64; --line:#e4e8e4;
  --track:#eceeec; --held:#1f8a5b; --review:#c07d1e; --conflict:#c0405a; --accent:#1f8a5b;
  --serif:Georgia,"Times New Roman",serif;
  --mono:ui-monospace,"SF Mono","Cascadia Code",Menlo,Consolas,monospace;
  --ui:system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;
}
@media (prefers-color-scheme:dark){:root{
  --bg:#0e1512; --surface:#141c18; --ink:#e6ebe7; --muted:#93a39a; --line:#243128;
  --track:#1c2620; --held:#43c088; --review:#e0a343; --conflict:#e0637d; --accent:#43c088;
}}
:root[data-theme="dark"]{
  --bg:#0e1512; --surface:#141c18; --ink:#e6ebe7; --muted:#93a39a; --line:#243128;
  --track:#1c2620; --held:#43c088; --review:#e0a343; --conflict:#e0637d; --accent:#43c088;
}
:root[data-theme="light"]{
  --bg:#f5f6f4; --surface:#ffffff; --ink:#1a2420; --muted:#5c6b64; --line:#e4e8e4;
  --track:#eceeec; --held:#1f8a5b; --review:#c07d1e; --conflict:#c0405a; --accent:#1f8a5b;
}
*{box-sizing:border-box}
.hk{background:var(--bg);color:var(--ink);font-family:var(--ui);line-height:1.5;
  padding:clamp(20px,4vw,52px);max-width:940px;margin:0 auto;}
.hk h1{font-family:var(--serif);font-weight:600;font-size:clamp(24px,4vw,34px);
  margin:0 0 2px;letter-spacing:-.01em;text-wrap:balance;}
.hk .sub{color:var(--muted);font-size:13px;margin-bottom:26px;}
.hk .grid{display:grid;gap:16px;grid-template-columns:repeat(auto-fit,minmax(280px,1fr));}
.hk .card{background:var(--surface);border:1px solid var(--line);border-radius:12px;
  padding:20px 22px;}
.hk .card.wide{grid-column:1/-1;}
.hk .eyebrow{font-size:11px;text-transform:uppercase;letter-spacing:.09em;
  color:var(--muted);margin:0 0 14px;font-weight:600;}
.hk .hero{display:flex;align-items:baseline;gap:14px;flex-wrap:wrap;}
.hk .big{font-family:var(--mono);font-variant-numeric:tabular-nums;
  font-size:clamp(44px,9vw,68px);font-weight:600;color:var(--accent);line-height:1;}
.hk .big small{font-size:.4em;color:var(--muted);font-weight:500;}
.hk .heldlabel{font-family:var(--serif);font-size:17px;color:var(--ink);}
.hk .seg{display:flex;height:14px;border-radius:7px;overflow:hidden;margin:18px 0 12px;
  background:var(--track);gap:2px;}
.hk .seg span{display:block;height:100%;}
.hk .legend{display:flex;gap:18px;flex-wrap:wrap;font-size:13px;color:var(--muted);}
.hk .legend b{color:var(--ink);font-family:var(--mono);font-variant-numeric:tabular-nums;}
.hk .dot{display:inline-block;width:9px;height:9px;border-radius:3px;
  margin-right:6px;vertical-align:middle;}
.hk .row{display:grid;grid-template-columns:1fr;gap:5px;margin:13px 0;}
.hk .row .rt{display:flex;justify-content:space-between;align-items:baseline;
  font-size:13px;gap:10px;}
.hk .row .name{color:var(--ink);overflow:hidden;text-overflow:ellipsis;white-space:nowrap;}
.hk .row .pct{font-family:var(--mono);font-variant-numeric:tabular-nums;color:var(--muted);}
.hk .row .pct b{color:var(--accent);}
.hk .bar{height:9px;border-radius:5px;background:var(--track);overflow:hidden;}
.hk .bar>i{display:block;height:100%;border-radius:5px;background:var(--accent);min-width:2px;}
.hk .fail{display:flex;flex-wrap:wrap;gap:8px;}
.hk .chip{font-size:12px;font-family:var(--mono);border:1px solid var(--line);
  border-radius:999px;padding:5px 11px;color:var(--ink);}
.hk .chip b{color:var(--conflict);}
.hk .empty{color:var(--muted);font-size:14px;}
.hk footer{color:var(--muted);font-size:11px;margin-top:26px;
  border-top:1px solid var(--line);padding-top:12px;}
"""


def _bar_row(name: str, rate: float, count: int) -> str:
    return (f'<div class="row"><div class="rt">'
            f'<span class="name">{html.escape(name)}</span>'
            f'<span class="pct"><b>{rate:.0%}</b> · {count} claim{"s" if count != 1 else ""}</span>'
            f'</div><div class="bar"><i style="width:{max(rate*100,1):.1f}%"></i></div></div>')


def render_body(board: Scoreboard) -> str:
    v = board.view()
    o = v["overall"]
    n = o["assessments"]
    if not n:
        return ('<div class="hk"><h1>Honesty track record</h1>'
                '<p class="empty">No assessments recorded yet. Run some claims through the '
                'honesty server, then regenerate.</p></div>')
    span = ""
    if v["timespan"]["first"]:
        span = f'{v["timespan"]["first"][:10]} – {v["timespan"]["last"][:10]} · '
    total = max(n, 1)
    seg = ""
    for key, color in (("accept", "--held"), ("quarantine", "--review"), ("reject", "--conflict")):
        w = o[key] / total * 100
        if w:
            seg += f'<span style="width:{w:.2f}%;background:var({color})"></span>'
    legend = (f'<span><i class="dot" style="background:var(--held)"></i>Held <b>{o["accept"]}</b></span>'
              f'<span><i class="dot" style="background:var(--review)"></i>Review <b>{o["quarantine"]}</b></span>'
              f'<span><i class="dot" style="background:var(--conflict)"></i>Conflict <b>{o["reject"]}</b></span>')

    def panel(title, rows):
        if not rows:
            return ""
        body = "".join(_bar_row(k, s["grounding_rate"], s["assessments"])
                       for k, s in sorted(rows.items(), key=lambda kv: -kv[1]["grounding_rate"]))
        return f'<div class="card"><p class="eyebrow">{title}</p>{body}</div>'

    proposers = panel("Held up · by proposer", v["by_proposer"])
    tags = "" if list(v["by_tag"]) == ["(untagged)"] else panel("Held up · by domain", v["by_tag"])
    fails = ""
    if v["failure_modes"]:
        chips = "".join(f'<span class="chip">{html.escape(k.replace("_", " ").title())} '
                        f'<b>{c}</b></span>' for k, c in v["failure_modes"].items())
        fails = f'<div class="card wide"><p class="eyebrow">Why claims did not hold up</p><div class="fail">{chips}</div></div>'

    return f"""<div class="hk">
  <h1>Honesty track record</h1>
  <p class="sub">{span}standing, not truth — how often claims were actually backed by a receipt</p>
  <div class="grid">
    <div class="card wide">
      <p class="eyebrow">Grounding rate</p>
      <div class="hero"><div class="big">{o['grounding_rate']*100:.0f}<small>%</small></div>
        <div class="heldlabel">of {n} claims held up<br>
        <span class="sub" style="font-size:12px">review rate {o['review_rate']:.0%}</span></div></div>
      <div class="seg">{seg}</div>
      <div class="legend">{legend}</div>
    </div>
    {proposers}{tags}{fails}
  </div>
  <footer>Generated by halotheia.scorekeeping from a hash-chained honesty ledger. A verdict certifies
  that a real access event backed a claim in-session — not that the claim is true in the world.</footer>
</div>"""


def render_html(board: Scoreboard) -> str:
    """Full standalone document (openable locally)."""
    return ("<!doctype html><html lang=\"en\"><head><meta charset=\"utf-8\">"
            "<meta name=\"viewport\" content=\"width=device-width,initial-scale=1\">"
            "<title>Honesty track record</title><style>"
            "html,body{margin:0}body{background:var(--bg,#f5f6f4)}" + _STYLE +
            f"</style></head><body>{render_body(board)}</body></html>")


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="halotheia.scorekeeping")
    parser.add_argument("ledgers", nargs="+", type=Path)
    parser.add_argument("--json", action="store_true", help="emit the report as JSON")
    parser.add_argument("--html", type=Path, default=None, help="write a self-contained dashboard")
    args = parser.parse_args(argv)
    board = score(load_assessments(args.ledgers))
    if args.html is not None:
        args.html.write_text(render_html(board), encoding="utf-8")
        print(f"dashboard: {args.html}")
    if args.json:
        print(json.dumps(board.view(), indent=1))
    if not args.html and not args.json:
        print(render(board))


if __name__ == "__main__":
    main()
