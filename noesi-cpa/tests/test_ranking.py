# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""Materiality-weighted ranking of the structural research queue."""

from types import SimpleNamespace as NS

from noesis.audit.ranking import apply_materiality, rank_research_queue
from noesis.seam.verdict import SeamVerdict


def _orphan(entity: str, amount: float, pnum: str) -> SeamVerdict:
    return SeamVerdict(
        domain="rockwood_structural",
        key=("triage_disbursement", pnum),
        verdict="ORPHAN",
        policy="rockwood.structural_triage_v1",
        sources=("Payments",),
        score=amount,
        reason=f"payment {pnum} references no observed voucher",
        evidence={"finding_class": "EXPECTED_BUT_MISSING", "entity": entity},
    )


def _structural(research, per_entity, cleared):
    return {
        "triage": NS(research=research, cleared=cleared),
        "fusion": NS(per_entity=per_entity),
    }


def test_ranks_by_believed_dollars_not_belief_alone():
    # BIG: high exposure, modest belief.  TINY: tiny exposure, high belief.
    research = [
        _orphan("vendor:BIG", 6000.0, "P1"),
        _orphan("vendor:TINY", 500.0, "P2"),
    ]
    per_entity = [
        {"entity": "vendor:BIG", "belief": 0.70, "max_conflict": 0.1},
        {"entity": "vendor:TINY", "belief": 0.99, "max_conflict": 0.1},
    ]
    result = rank_research_queue(_structural(research, per_entity, []))

    # Believed dollars at risk: BIG 6000*0.70=4200 >> TINY 500*0.99=495.
    assert [r.entity for r in result.ranked] == ["vendor:BIG", "vendor:TINY"]
    assert result.ranked[0].risk_score == 4200.0
    # ...even though ranking by belief ALONE would have put TINY first.
    assert result.ranked[0].belief < result.ranked[1].belief


def test_exposure_is_additive_across_an_entitys_findings():
    research = [
        _orphan("vendor:A", 1000.0, "P1"),
        _orphan("vendor:A", 2500.0, "P2"),
    ]
    per_entity = [{"entity": "vendor:A", "belief": 1.0, "max_conflict": 0.0}]
    result = rank_research_queue(_structural(research, per_entity, []))

    assert len(result.ranked) == 1
    row = result.ranked[0]
    assert row.n_findings == 2
    assert row.exposure == 3500.0            # additive quantale fold
    assert row.exposure_algebra == "komposos_additive_quantale"
    assert row.risk_score == 3500.0


def test_single_detector_entity_is_surfaced_with_proxy_belief():
    # Not present in fusion (only one detector) -> current fusion view drops it.
    research = [_orphan("vendor:LONE", 3500.0, "P9")]
    result = rank_research_queue(_structural(research, per_entity=[], cleared=[]))

    assert [r.entity for r in result.ranked] == ["vendor:LONE"]
    row = result.ranked[0]
    assert row.belief_source == "single_detector_proxy"
    # triage_orphan prior: concern 0.85 x reliability 0.9 = 0.765.
    assert row.belief == 0.765
    assert row.risk_score == round(3500.0 * 0.765, 2)


def test_materiality_splits_individual_vs_aggregate():
    research = [
        _orphan("vendor:BIG", 6000.0, "P1"),
        _orphan("vendor:SMALL", 500.0, "P2"),
    ]
    per_entity = [
        {"entity": "vendor:BIG", "belief": 0.8, "max_conflict": 0.1},
        {"entity": "vendor:SMALL", "belief": 0.8, "max_conflict": 0.1},
    ]
    result = rank_research_queue(_structural(research, per_entity, []), materiality=5000)

    stats = result.stats
    assert stats["individually_material"] == 1
    assert stats["immaterial_in_isolation_aggregate"] == 500.0
    assert stats["aggregate_exposure"] == 6500.0
    big = next(r for r in result.ranked if r.entity == "vendor:BIG")
    small = next(r for r in result.ranked if r.entity == "vendor:SMALL")
    assert big.individually_material is True
    assert small.individually_material is False


def test_apply_materiality_reflags_without_reordering():
    research = [
        _orphan("vendor:BIG", 6000.0, "P1"),
        _orphan("vendor:SMALL", 500.0, "P2"),
    ]
    per_entity = [
        {"entity": "vendor:BIG", "belief": 0.9, "max_conflict": 0.0},
        {"entity": "vendor:SMALL", "belief": 0.9, "max_conflict": 0.0},
    ]
    base = rank_research_queue(_structural(research, per_entity, [])).to_dict()
    order = [r["entity"] for r in base["ranked"]]

    applied = apply_materiality(base, 5000)
    # Order is unchanged; only flags/stats move.
    assert [r["entity"] for r in applied["ranked"]] == order
    assert applied["stats"]["individually_material"] == 1
    assert applied["stats"]["immaterial_in_isolation_aggregate"] == 500.0
    flags = {r["entity"]: r["individually_material"] for r in applied["ranked"]}
    assert flags == {"vendor:BIG": True, "vendor:SMALL": False}


def test_apply_materiality_zero_means_unset():
    research = [_orphan("vendor:A", 100.0, "P1")]
    per_entity = [{"entity": "vendor:A", "belief": 0.9, "max_conflict": 0.0}]
    base = rank_research_queue(_structural(research, per_entity, [])).to_dict()
    applied = apply_materiality(base, 0)
    assert applied["stats"]["individually_material"] is None
    assert applied["ranked"][0]["individually_material"] is None


def test_refuses_when_no_triage():
    result = rank_research_queue({})
    assert result.ranked == []
    assert result.refusals[0]["procedure"] == "materiality_ranking"


def test_rows_reference_existing_sealed_receipt_ids():
    research = [_orphan("vendor:A", 100.0, "P1")]
    per_entity = [{"entity": "vendor:A", "belief": 0.9, "max_conflict": 0.0}]
    result = rank_research_queue(_structural(research, per_entity, []))
    row = result.ranked[0]
    # No new receipts minted: the row cites the research finding's own id.
    assert row.receipt_ids == [research[0].receipt_id]
    assert len(row.receipt_ids[0]) == 64
