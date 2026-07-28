# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""Materiality-weighted ranking of the structural research queue.

This is NOT a new detector and it manufactures no concern. It is an **ordering
overlay** on the research findings the structural engine already produced and
sealed. Auditors triage on *dollars at risk adjusted by how much they believe
the concern* -- not on detector count or alphabetical entity id (which is how the
raw fusion list currently comes out). This module makes that triage explicit.

The algebra is KOMPOSOS's §F "materiality-as-quantale" idea, applied literally:

* **Exposure** aggregates a vendor's research-finding amounts in the **additive
  quantale** ([0, inf), +, 0) -- dollars at risk accumulate additively.
* **Belief** is the entity's structural belief: the Dempster-Shafer fused belief
  where fusion ran (>=2 independent detectors), else a discounted single-detector
  proxy (the DS belief of one reliability-discounted mass on {CONCERN}). Belief
  composes multiplicatively -- it is a confidence in [0, 1], never added.
* **Risk score** = exposure x belief -- believed dollars at risk. This is the
  ranking key.

Honesty rules kept: every ranked row references the *existing* sealed receipt
ids (no new receipts, no re-scoring of evidence); the exception/advisory wall is
untouched (these were already research items, never proved exceptions); a vendor
whose belief comes from a single detector is labelled as such; and if the
KOMPOSOS quantale cannot be imported we say which algebra was used rather than
pretending. Materiality is optional -- given, it also splits individually
material vs immaterial-in-isolation (which then feed the existing SAD in
aggregate).
"""

from __future__ import annotations

import sys
from dataclasses import dataclass, field

from noesis.audit.fusion import _PRIOR
from noesis.audit.structural import _LOCAL_KOMPOSOS, _jsonable

# Which per-detector prior backs a research verdict when the entity was not fused.
_VERDICT_DETECTOR = {"ORPHAN": "triage_orphan", "CLASH": "triage_clash"}


def _additive_quantale():
    """KOMPOSOS additive quantale ([0,inf), +, 0), or None if unavailable."""
    root = str(_LOCAL_KOMPOSOS)
    if root not in sys.path:
        sys.path.insert(0, root)
    try:
        from categorical.quantales import ADDITIVE_QUANTALE  # type: ignore
        return ADDITIVE_QUANTALE
    except ImportError:  # pragma: no cover - depends on host machine
        return None


def _fold_exposure(amounts: list[float]) -> tuple[float, str]:
    """Sum amounts through the additive quantale; fall back to plain sum."""
    quantale = _additive_quantale()
    if quantale is None:
        return round(sum(amounts), 2), "fallback_sum"
    total = quantale.unit  # 0.0
    for a in amounts:
        total = quantale.tensor(total, a)
    return round(total, 2), "komposos_additive_quantale"


def _proxy_belief(verdicts: list[str]) -> float:
    """DS belief of a single reliability-discounted mass on {CONCERN}.

    For a lone detector, belief(CONCERN) = concern_mass x reliability. Multiple
    findings from the *same* detector are correlated, so we take the max rather
    than inflating belief by pretending they are independent.
    """
    best = 0.0
    for verdict in verdicts:
        detector = _VERDICT_DETECTOR.get(verdict)
        if detector is None:
            continue
        concern, reliability = _PRIOR[detector]
        best = max(best, float(concern or 0.0) * float(reliability))
    return round(best, 4)


@dataclass
class RankedEntity:
    entity: str
    n_findings: int
    exposure: float
    belief: float
    belief_source: str          # "dempster_shafer" | "single_detector_proxy"
    risk_score: float           # exposure x belief -- the ranking key
    verdicts: list[str]
    cleared_count: int          # benign context (clean disbursements)
    receipt_ids: list[str]
    exposure_algebra: str
    individually_material: bool | None = None

    def to_dict(self) -> dict:
        return _jsonable(self.__dict__)


@dataclass
class RankingResult:
    ranked: list[RankedEntity] = field(default_factory=list)
    aggregate_exposure: float = 0.0
    materiality: float | None = None
    refusals: list[dict] = field(default_factory=list)

    @property
    def stats(self) -> dict:
        material = [r for r in self.ranked if r.individually_material]
        return {
            "entities": len(self.ranked),
            "aggregate_exposure": self.aggregate_exposure,
            "materiality": self.materiality,
            "individually_material": len(material) if self.materiality else None,
            "immaterial_in_isolation_aggregate": round(
                sum(r.exposure for r in self.ranked if not r.individually_material), 2
            ) if self.materiality else None,
        }

    def to_dict(self) -> dict:
        return {
            "stats": self.stats,
            "ranked": [r.to_dict() for r in self.ranked],
            "refusals": self.refusals,
        }


def rank_research_queue(
    structural_result: dict, materiality: float | None = None
) -> RankingResult:
    """Rank the research queue by believed dollars at risk (exposure x belief)."""
    result = RankingResult(materiality=materiality)
    triage = structural_result.get("triage")
    if triage is None:
        result.refusals.append({
            "finding_class": "REFUSAL",
            "procedure": "materiality_ranking",
            "reason": "no triage result to rank (structural engine did not run)",
        })
        return result

    fusion = structural_result.get("fusion")
    fused_belief = {
        pe["entity"]: pe["belief"]
        for pe in getattr(fusion, "per_entity", []) or []
    }
    cleared_by_entity: dict[str, int] = {}
    for item in getattr(triage, "cleared", []) or []:
        entity = item.get("entity")
        if entity:
            cleared_by_entity[entity] = cleared_by_entity.get(entity, 0) + 1

    # Group the (already-sealed) research findings by entity.
    grouped: dict[str, list] = {}
    for verdict in getattr(triage, "research", []) or []:
        entity = verdict.evidence.get("entity")
        if entity:
            grouped.setdefault(entity, []).append(verdict)

    for entity, findings in grouped.items():
        amounts = [abs(float(v.score or 0.0)) for v in findings]
        exposure, algebra = _fold_exposure(amounts)
        verdicts = [v.verdict for v in findings]
        if entity in fused_belief:
            belief, source = fused_belief[entity], "dempster_shafer"
        else:
            belief, source = _proxy_belief(verdicts), "single_detector_proxy"
        result.ranked.append(RankedEntity(
            entity=entity,
            n_findings=len(findings),
            exposure=exposure,
            belief=belief,
            belief_source=source,
            risk_score=round(exposure * belief, 2),
            verdicts=verdicts,
            cleared_count=cleared_by_entity.get(entity, 0),
            receipt_ids=[v.receipt_id for v in findings],
            exposure_algebra=algebra,
            individually_material=(
                exposure >= materiality if materiality is not None else None
            ),
        ))

    result.ranked.sort(key=lambda r: r.risk_score, reverse=True)
    result.aggregate_exposure = round(sum(r.exposure for r in result.ranked), 2)
    return result


def apply_materiality(ranking: dict, materiality: float | None) -> dict:
    """Recompute the material/immaterial split + stats from a built ranking dict.

    Pure and cheap: no detector re-runs, and the **order never changes** (rank =
    exposure x belief, which is materiality-independent). Only the
    individually-material flags and the aggregate split move with the threshold,
    so a live materiality lever can call this without re-auditing. A falsy
    materiality (0 or None) means "not set" -> no flags. Reuses the ordered rows
    the tested ``rank_research_queue`` produced.
    """
    active = materiality if materiality else None
    rows = []
    for r in ranking.get("ranked", []):
        row = dict(r)
        row["individually_material"] = (
            row["exposure"] >= active if active is not None else None
        )
        rows.append(row)
    total = round(sum(r["exposure"] for r in rows), 2)
    material = [r for r in rows if r["individually_material"]]
    return {
        "ranked": rows,
        "refusals": ranking.get("refusals", []),
        "stats": {
            "entities": len(rows),
            "aggregate_exposure": total,
            "materiality": active,
            "individually_material": len(material) if active is not None else None,
            "immaterial_in_isolation_aggregate": round(
                sum(r["exposure"] for r in rows if not r["individually_material"]), 2
            ) if active is not None else None,
        },
    }


def _render(result: RankingResult) -> str:
    lines = [
        "Materiality-weighted research queue "
        f"(materiality={result.materiality})",
        "",
        f"{'#':>2}  {'entity':24} {'n':>2} {'exposure':>12} "
        f"{'belief':>7} {'risk($)':>12}  belief_source / material",
        "-" * 92,
    ]
    for i, r in enumerate(result.ranked, 1):
        mat = ""
        if result.materiality is not None:
            mat = "  MATERIAL" if r.individually_material else "  (immaterial alone)"
        lines.append(
            f"{i:>2}  {r.entity:24} {r.n_findings:>2} {r.exposure:>12,.2f} "
            f"{r.belief:>7.3f} {r.risk_score:>12,.2f}  {r.belief_source}{mat}"
        )
    s = result.stats
    lines += [
        "-" * 92,
        f"aggregate exposure ${result.aggregate_exposure:,.2f} across "
        f"{s['entities']} vendors",
    ]
    if result.materiality is not None:
        lines.append(
            f"individually material: {s['individually_material']} · "
            f"immaterial-in-isolation aggregate "
            f"${s['immaterial_in_isolation_aggregate']:,.2f} "
            f"(flows to the Summary of Audit Differences)"
        )
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    import argparse

    from noesis.audit.rockwood import read_tables
    from noesis.audit.structural import run_structural_audit

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--acl",
        default="data/external/audit/acl_sample/extracted/ACL_Rockwood/"
        "ACL_Rockwood.ACL",
    )
    parser.add_argument("--materiality", type=float, default=None)
    args = parser.parse_args(argv)

    tables = read_tables(args.acl)
    structural = run_structural_audit(tables)
    result = rank_research_queue(structural, materiality=args.materiality)
    print(_render(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
