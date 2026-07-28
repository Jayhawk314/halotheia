# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""Head-to-head: a fair ACL AP script vs noesi's structural engine.

Runs both engines on the same Rockwood data — the injected copy (which has a
ground-truth manifest) and the real pristine copy (which does not) — and reports,
honestly:

* what each engine catches on the injected conditions (recall / specificity);
* which injected conditions each catches that the other does not;
* the review-queue size each produces on the real data.

Honesty guards: the ACL side is a deliberately strong reimplementation, not the
ACL product (whose maturity, coverage, scale, and support exceed noesi's); Rockwood
is development data with self-authored injections, so this is approach comparison,
not independent field accuracy. It is labelled as such.
"""

from __future__ import annotations

import argparse
import json
from time import perf_counter

from noesis.audit.acl_baseline import run_acl_baseline
from noesis.audit.benchmark import (
    _flatten,
    _new_findings,
    _structural_components,
    score_findings,
)
from noesis.audit.injections import inject_rockwood
from noesis.audit.rockwood import read_tables
from noesis.audit.structural import run_structural_audit


_STATUS = "DEVELOPMENT_APPROACH_COMPARISON_NOT_INDEPENDENT_ACCURACY"


def _anomaly_ids(manifest) -> list[str]:
    return [e.id for e in manifest if e.expected == "anomaly"]


def head_to_head(pristine_tables: dict) -> dict:
    injected = inject_rockwood(pristine_tables)
    manifest = injected.manifest

    # --- injected copy: score both engines against ground truth -------------
    acl_start = perf_counter()
    acl_new = _new_findings(
        run_acl_baseline(injected.tables), run_acl_baseline(pristine_tables)
    )
    acl_seconds = perf_counter() - acl_start
    acl_score = score_findings(acl_new, manifest)

    struct_start = perf_counter()
    inj_components, _ = _structural_components(injected.tables)
    pris_components, _ = _structural_components(pristine_tables)
    struct_new = _flatten({
        name: _new_findings(inj_components[name], pris_components[name])
        for name in inj_components
    })
    struct_seconds = perf_counter() - struct_start
    struct_score = score_findings(struct_new, manifest)

    unique_to_noesi = [
        i for i in _anomaly_ids(manifest)
        if struct_score["detected"][i] and not acl_score["detected"][i]
    ]
    unique_to_acl = [
        i for i in _anomaly_ids(manifest)
        if acl_score["detected"][i] and not struct_score["detected"][i]
    ]

    # --- real pristine copy: review-queue size (no ground truth) ------------
    acl_pristine = run_acl_baseline(pristine_tables)
    structural = run_structural_audit(pristine_tables)
    triage = structural["triage"]
    review = {
        "acl_exception_rows": len(acl_pristine),
        "noesi_research_queue": len(triage.research),
        "noesi_fused_entities": len(structural["fusion"].fused),
        "noesi_relational_twins": sum(
            1 for f in structural["findings"]
            if f.evidence.get("mechanism") == "audit_yoneda_fingerprint_on_komposos_category"
        ),
        "noesi_cycles": structural["cycles"]["cycles"],
        "noesi_cleared_sealed": len(triage.cleared),
        "note": (
            "ACL and noesi units differ (exception rows vs research queue + fused "
            "entities); compare direction, not a single ratio. noesi additionally "
            "seals a CLEARED batch that needs no review."
        ),
    }

    return {
        "status": _STATUS,
        "accuracy_claim_allowed": False,
        "manifest": [e.to_dict() for e in manifest],
        "injected_scores": {
            "acl_script": {
                "recall": acl_score["recall"],
                "specificity": acl_score["specificity"],
                "true_positive": acl_score["true_positive"],
                "false_positive": acl_score["false_positive"],
                "detected": acl_score["detected"],
                "runtime_seconds": round(acl_seconds, 3),
            },
            "noesi_structural": {
                "recall": struct_score["recall"],
                "specificity": struct_score["specificity"],
                "true_positive": struct_score["true_positive"],
                "false_positive": struct_score["false_positive"],
                "detected": struct_score["detected"],
                "runtime_seconds": round(struct_seconds, 3),
            },
        },
        "caught_only_by_noesi": unique_to_noesi,
        "caught_only_by_acl": unique_to_acl,
        "review_queue_on_real_data": review,
        "limits": [
            "The ACL side is a strong reimplementation, not the ACL product; the "
            "product's coverage, scale, and support exceed noesi's.",
            "Rockwood is development data with self-authored injections; this is an "
            "approach comparison, not independent field accuracy.",
        ],
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--acl-corpus", default=(
        "data/external/audit/acl_sample/extracted/ACL_Rockwood/ACL_Rockwood.ACL"))
    ap.add_argument("--out", default="state/head_to_head_acl_vs_noesi.json")
    args = ap.parse_args(argv)

    report = head_to_head(read_tables(args.acl_corpus))
    from pathlib import Path
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(json.dumps(report, indent=2, default=str), encoding="utf-8")

    a = report["injected_scores"]["acl_script"]
    n = report["injected_scores"]["noesi_structural"]
    print(f"status: {report['status']}")  # noqa: T201
    print("\ninjected conditions (ground truth) - recall / specificity:")  # noqa: T201
    print(f"  ACL script       recall {a['recall']}  specificity {a['specificity']}  "  # noqa: T201
          f"({a['runtime_seconds']}s)")
    print(f"  noesi structural recall {n['recall']}  specificity {n['specificity']}  "  # noqa: T201
          f"({n['runtime_seconds']}s)")
    print(f"\ncaught ONLY by noesi: {report['caught_only_by_noesi']}")  # noqa: T201
    print(f"caught ONLY by ACL:   {report['caught_only_by_acl']}")  # noqa: T201
    r = report["review_queue_on_real_data"]
    print("\nreview queue on real Rockwood (5241 payments):")  # noqa: T201
    print(f"  ACL exception rows : {r['acl_exception_rows']}")  # noqa: T201
    print(f"  noesi research     : {r['noesi_research_queue']} + "  # noqa: T201
          f"{r['noesi_fused_entities']} fused + {r['noesi_relational_twins']} twins + "
          f"{r['noesi_cycles']} cycles  (and {r['noesi_cleared_sealed']} sealed cleared)")
    print(f"\nwrote {args.out}")  # noqa: T201
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
