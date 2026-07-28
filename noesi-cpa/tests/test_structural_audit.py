# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""Tests for audit-scoped KOMPOSOS structural coherence."""

from datetime import date
from types import SimpleNamespace as NS

from noesis.audit.structural import (
    AccountingEdge,
    AccountingGraph,
    EvidenceRef,
    build_rockwood_accounting_graph,
    content_hash,
    directed_round_trip_findings,
    document_chain_findings,
    relational_twin_findings,
)


def table(records):
    return NS(records=records)


def clean_twin_tables():
    pos = []
    vouchers = []
    payments = []
    for suffix, vendor in (("1", "V1"), ("2", "V2")):
        pos.append({
            "po_number": f"PO{suffix}",
            "vendor_number": vendor,
            "po_amount": 100.0,
            "po_date": date(2026, 1, 1),
            "created_by": "U1",
            "created_on": date(2026, 1, 1),
            "approved_by": "U2",
            "approved_on": date(2026, 1, 1),
        })
        vouchers.append({
            "voucher_number": f"VO{suffix}",
            "po_number": f"PO{suffix}",
            "vendor_number": vendor,
            "voucher_amount": 100.0,
            "voucher_date": date(2026, 1, 2),
            "created_by": "U1",
            "created_on": date(2026, 1, 2),
            "approved_by": "U2",
            "approved_on": date(2026, 1, 2),
        })
        payments.append({
            "payment_number": f"P{suffix}",
            "voucher_number": f"VO{suffix}",
            "vendor_number": vendor,
            "payment_amount": 100.0,
            "payment_date": date(2026, 1, 3),
            "created_by": "U1",
            "created_on": date(2026, 1, 3),
            "approved_by": "U2",
            "approved_on": date(2026, 1, 3),
        })
    return {
        "Vendors": table([
            {"vendor_number": "V1", "vendor_name": "Alpha"},
            {"vendor_number": "V2", "vendor_name": "Alpha Holdings"},
        ]),
        "Employees": table([
            {"employee_number": "U1"}, {"employee_number": "U2"}
        ]),
        "Purchase_orders": table(pos),
        "Vouchers": table(vouchers),
        "Payments": table(payments),
    }


def test_accounting_graph_separates_reference_value_and_hashes_rows():
    tables = clean_twin_tables()
    graph = build_rockwood_accounting_graph(tables)
    assert {"reference", "value_flow", "control"} <= {
        edge.edge_kind for edge in graph.edges
    }
    assert len([e for e in graph.edges if e.edge_kind == "value_flow"]) == 2
    payment = graph.nodes["payment:P1"]
    assert len(payment.evidence.content_hash) == 64
    assert payment.evidence.content_hash == content_hash(
        tables["Payments"].records[0]
    )


def test_document_chain_routes_only_incoherent_chain_and_refuses_gl():
    tables = clean_twin_tables()
    tables["Payments"].records.append({
        "payment_number": "P3",
        "voucher_number": "MISSING",
        "vendor_number": "V1",
        "payment_amount": 50.0,
        "payment_date": date(2026, 1, 4),
        "created_by": "U1",
        "approved_by": "U2",
    })
    findings, routing = document_chain_findings(tables)
    assert routing == {
        "population": 3, "escalated": 1, "escalated_pct": 33.333,
        "control_observations": 0,
        "self_approval_rate": 0.0,
        "self_approval_used_for_routing": False,
    }
    finding = findings[0]
    assert finding.verdict == "ORPHAN"
    assert finding.evidence["finding_class"] == "EXPECTED_BUT_MISSING"
    assert finding.evidence["graph_path"][1] == "voucher:MISSING"
    assert "no GL table" in finding.evidence["limits"]
    assert len(finding.receipt_id) == 64


def test_pervasive_self_approval_becomes_one_control_observation():
    tables = clean_twin_tables()
    for payment in tables["Payments"].records:
        payment["approved_by"] = payment["created_by"]
    findings, routing = document_chain_findings(tables)
    controls = [f for f in findings
                if f.evidence.get("finding_class") == "CONTROL_OBSERVATION"]
    assert len(controls) == 1
    assert controls[0].evidence["check"] == "segregation_of_duties"
    assert controls[0].evidence["self_approval_rate"] == 1.0
    assert routing["control_observations"] == 1


def test_yoneda_style_twins_run_on_local_komposos_category():
    findings, routing, refusals = relational_twin_findings(
        clean_twin_tables()
    )
    assert refusals == []
    assert routing["population"] == 2
    assert routing["candidates"] == routing["escalated"] == 1
    assert len(findings) == 1
    finding = findings[0]
    assert finding.verdict == "TENSION"
    assert finding.evidence["finding_class"] == "STRUCTURAL_ANOMALY"
    assert (
        finding.evidence["mechanism"]
        == "audit_yoneda_fingerprint_on_komposos_category"
    )
    assert finding.evidence["left_feature_paths"] > 0
    assert "not proof" in finding.evidence["limits"]


def flow_ref(row):
    record = {"flow": row}
    return EvidenceRef("Flows", row, str(row), content_hash(record))


def test_round_trip_needs_amount_time_coherence_and_is_not_called_fraud():
    graph = AccountingGraph()
    graph.add_edge(AccountingEdge(
        "entity:A", "entity:B", "transfer", "value_flow",
        amount=100.0, occurred_on=date(2026, 1, 1),
        evidence=(flow_ref(1),),
    ))
    graph.add_edge(AccountingEdge(
        "entity:B", "entity:A", "transfer", "value_flow",
        amount=99.0, occurred_on=date(2026, 1, 2),
        evidence=(flow_ref(2),),
    ))
    findings, stats = directed_round_trip_findings(graph)
    assert stats["cycles"] == 1
    assert len(findings) == 1
    assert findings[0].evidence["finding_class"] == "STRUCTURAL_ANOMALY"
    assert "not fraud" in findings[0].evidence["limits"]


def test_reversal_control_is_suppressed():
    graph = AccountingGraph()
    graph.add_edge(AccountingEdge(
        "entity:A", "entity:B", "transfer", "value_flow",
        amount=100.0, occurred_on=date(2026, 1, 1),
        evidence=(flow_ref(1),),
    ))
    graph.add_edge(AccountingEdge(
        "entity:B", "entity:A", "transfer", "value_flow",
        amount=100.0, occurred_on=date(2026, 1, 2),
        evidence=(flow_ref(2),), metadata={"flow_type": "reversal"},
    ))
    findings, stats = directed_round_trip_findings(graph)
    assert findings == []
    assert stats["legitimate_suppressed"] == 1
