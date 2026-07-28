# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""Falsifiable benchmark for the local scalar CLASH policy.

The generic, grid-shaped, and sec-shaped cases here are all synthetic. They
test one mechanism: preserve source identity, align by key, and compare the two
numbers before any merge can erase a symmetric disagreement.

Run the separate repository_result module to exercise the actual GRID, SEC,
CHEM, and SILICON workflows; their domain policies are not scalar z-gap readers.
"""

from __future__ import annotations

from collections import Counter

from noesis.seam.checker import ClashChecker, MergedChecker, score
from noesis.seam.domains import grid_seam, sec_seam
from noesis.seam.model import SeamCase
from noesis.seam.synthetic import generic_seam


def evaluate(case: SeamCase) -> dict:
    checker = ClashChecker(sources=case.sources)
    verdicts = checker.check(case.readings)
    proper = score(
        {verdict.key for verdict in verdicts if verdict.verdict == "CLASH"},
        case.truth_clashes,
    )
    merged = score(MergedChecker().flagged(case.readings), case.truth_clashes)
    counts = Counter(verdict.verdict for verdict in verdicts)
    return {
        "label": case.label,
        "proper": proper,
        "naive": merged,
        "n_clashes": len(case.truth_clashes),
        "orphans": counts["ORPHAN"],
        "ambiguous": counts["AMBIGUOUS"],
    }


def run() -> list[dict]:
    return [evaluate(case) for case in (generic_seam(), grid_seam(), sec_seam())]


def main() -> int:
    rows = run()
    ok = True
    print("SYNTHETIC SCALAR-POLICY BENCHMARK")  # noqa: T201
    print(  # noqa: T201
        f"{'shape':<9} {'clashes':>7} {'orphans':>7}  "
        f"{'proper P/R/F1':>22} {'merged R':>10}"
    )
    print("-" * 61)  # noqa: T201
    for row in rows:
        proper, merged = row["proper"], row["naive"]
        print(  # noqa: T201
            f"{row['label']:<9} {row['n_clashes']:>7} {row['orphans']:>7}  "
            f"{proper['precision']:>6.2f}/{proper['recall']:.2f}/{proper['f1']:.2f}"
            f"{'':>7} {merged['recall']:>10.2f}"
        )
        ok = (
            ok
            and proper["recall"] >= 0.9
            and proper["precision"] >= 0.9
            and merged["recall"] <= proper["recall"] - 0.5
            and row["ambiguous"] == 0
        )
    print()  # noqa: T201
    print(  # noqa: T201
        "The source-preserving scalar policy sees symmetric clashes that the merged\n"
        "control erased. GRID and SEC above are data shapes, not repo integrations."
    )
    print("PASS" if ok else "FAIL")  # noqa: T201
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
