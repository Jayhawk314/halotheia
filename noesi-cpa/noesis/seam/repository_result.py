# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""Falsifiable compatibility check against repository-native domain policies."""

from __future__ import annotations

from collections import Counter

from noesis.seam.external import ExternalResult, run_external


def evaluate(result: ExternalResult) -> dict:
    flagged = {verdict.key for verdict in result.verdicts if verdict.verdict == "CLASH"}
    truth = set(result.truth_clashes)
    true_positive = len(flagged & truth)
    precision = true_positive / len(flagged) if flagged else (1.0 if not truth else 0.0)
    recall = true_positive / len(truth) if truth else 1.0
    counts = Counter(verdict.verdict for verdict in result.verdicts)
    contract_match = all(
        verdict.evidence.get("native_gap_type")
        == verdict.evidence.get("expected_gap_type")
        for verdict in result.verdicts
        if "expected_gap_type" in verdict.evidence
    )
    return {
        "domain": result.domain,
        "repo": str(result.repo),
        "repo_checker": result.repo_checker,
        "precision": precision,
        "recall": recall,
        "counts": dict(counts),
        "metadata": result.metadata,
        "contract_match": contract_match,
    }


def run() -> list[dict]:
    return [
        evaluate(run_external(domain))
        for domain in ("grid", "sec", "chem", "silicon")
    ]


def main() -> int:
    rows = run()
    ok = True
    print("REPOSITORY-NATIVE SEAM COMPATIBILITY")  # noqa: T201
    print(  # noqa: T201
        f"{'domain':<7} {'P/R':>11} {'agree':>7} {'tension':>8} "
        f"{'clash':>7} {'orphan':>8} {'ambig':>7}"
    )
    print("-" * 65)  # noqa: T201
    for row in rows:
        counts = row["counts"]
        print(  # noqa: T201
            f"{row['domain']:<7} "
            f"{row['precision']:.2f}/{row['recall']:.2f} "
            f"{counts.get('AGREE', 0):>7} {counts.get('TENSION', 0):>8} "
            f"{counts.get('CLASH', 0):>7} {counts.get('ORPHAN', 0):>8} "
            f"{counts.get('AMBIGUOUS', 0):>7}"
        )
        print(f"        native checker: {row['repo_checker']}")  # noqa: T201
        ok = ok and row["precision"] == 1.0 and row["recall"] == 1.0
        if row["domain"] == "sec":
            observed = row["metadata"].get("observed_gap_types", {})
            ok = ok and row["contract_match"] and bool(observed)
    print()  # noqa: T201
    print(  # noqa: T201
        "These are repository-owned policies in isolated interpreters. Noesis only\n"
        "normalizes their evidence and makes gaps, refusals, and receipts explicit."
    )
    print("PASS" if ok else "FAIL")  # noqa: T201
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
