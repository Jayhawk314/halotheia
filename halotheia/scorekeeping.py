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


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="halotheia.scorekeeping")
    parser.add_argument("ledgers", nargs="+", type=Path)
    parser.add_argument("--json", action="store_true", help="emit the report as JSON")
    args = parser.parse_args(argv)
    board = score(load_assessments(args.ledgers))
    print(json.dumps(board.view(), indent=1) if args.json else render(board))


if __name__ == "__main__":
    main()
