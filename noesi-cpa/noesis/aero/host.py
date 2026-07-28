# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""host.py — boots the AERO monitor as a living loop and prints its warnings.

    python -m noesis.aero.host

Streams the synthetic fleet (or a real ``.h5`` via ``AERO_H5``) through the two
BLANK organs and the fixed drift/judge core, printing each engine's first
sustained drift warning with its lead time, and writing receipts to
``state/aero_receipts.jsonl``. Like the rest of noesis, every organ under
``noesis/aero/plugins/`` is a hot-swappable uxok plugin.
"""

from __future__ import annotations

import argparse
import asyncio
import os
import sys
from pathlib import Path

from uxok import Core, Plugin, event

from noesis.aero.plugins.drift_judge import DriftJudge
from noesis.aero.plugins.healthy_baseline import HealthyBaselineOrgan
from noesis.aero.plugins.ncmapss_reader import NCMAPSSReader

_STATE = Path(__file__).resolve().parent.parent.parent / "state"


class Alerter(Plugin):
    """Pure observer: prints drift warnings, signals done at stream end."""

    def __init__(self, done: asyncio.Event) -> None:
        super().__init__(name="alerter")
        self._done = done
        self.warnings = 0

    @event("aero.drift")
    async def _on_drift(self, ev) -> None:  # noqa: ANN001
        d = ev.data
        self.warnings += 1
        print(  # noqa: T201
            f"DRIFT  engine {d['engine']:>3}  cycle {d['warning_cycle']:>4}  "
            f"lead {d['lead_time']} cycles before failure  (score {d['score']:.1f})"
        )

    @event("aero.stream_end")
    async def _on_end(self, ev) -> None:  # noqa: ANN001
        self._done.set()


async def run(
    h5_path: str = "",
    n_engines: int = 6,
    timeout: float = 60.0,
    *,
    split: str = "dev",
    aggregation: str = "median",
    n_ref: int | None = None,
) -> int:
    done = asyncio.Event()
    reference_cycles = n_ref if n_ref is not None else (10 if h5_path else 120)
    configs = {
        "ncmapss_reader": {
            "h5_path": h5_path,
            "n_engines": n_engines,
            "split": split,
            "aggregation": aggregation,
        },
        "healthy_baseline": {"n_ref": reference_cycles},
        "drift_judge": {"receipts_path": str(_STATE / "aero_receipts.jsonl")},
    }
    async with Core(plugin_configs=configs) as core:
        alerter = Alerter(done)
        for plugin in (NCMAPSSReader(), HealthyBaselineOrgan(), DriftJudge(), alerter):
            await core.register_plugin(plugin)
        source = f"real {split} flights" if h5_path else f"{n_engines} synthetic engines"
        print(  # noqa: T201
            f"aero: watching {source}; baseline reference={reference_cycles} cycles"
        )
        try:
            await asyncio.wait_for(done.wait(), timeout=timeout)
        except TimeoutError:
            print("(timed out before stream end)")  # noqa: T201
        print(f"aero: {alerter.warnings} engines warned — receipts in state/aero_receipts.jsonl")  # noqa: T201
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="host the AERO drift monitor")
    parser.add_argument("--h5", default=os.environ.get("AERO_H5", ""))
    parser.add_argument(
        "--split",
        choices=("dev", "test"),
        default=os.environ.get("AERO_SPLIT", "dev"),
    )
    parser.add_argument("--aggregation", choices=("median", "mean"), default="median")
    parser.add_argument("--n-ref", type=int)
    parser.add_argument("--n-engines", type=int, default=6)
    parser.add_argument("--timeout", type=float, default=60.0)
    args = parser.parse_args(argv)
    return asyncio.run(
        run(
            h5_path=args.h5,
            n_engines=args.n_engines,
            timeout=args.timeout,
            split=args.split,
            aggregation=args.aggregation,
            n_ref=args.n_ref,
        )
    )


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        sys.exit(0)
