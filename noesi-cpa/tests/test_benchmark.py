# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""Tests for the explicitly non-independent blind-injection benchmark."""

from pathlib import Path

import pytest

from noesis.audit.benchmark import benchmark_rockwood
from noesis.audit.injections import inject_rockwood
from noesis.audit.rockwood import read_tables


_ACL = Path(
    "data/external/audit/acl_sample/extracted/ACL_Rockwood/ACL_Rockwood.ACL"
)


@pytest.mark.skipif(not _ACL.exists(), reason="Rockwood corpus not present")
def test_injector_preserves_pristine_and_keeps_private_manifest():
    pristine = read_tables(str(_ACL))
    counts = {
        name: len(table.records) for name, table in pristine.items()
    }
    injected = inject_rockwood(pristine)
    assert {
        name: len(table.records) for name, table in pristine.items()
    } == counts
    assert len(injected.manifest) == 8
    assert sum(entry.expected == "anomaly" for entry in injected.manifest) == 4
    assert sum(entry.expected == "control" for entry in injected.manifest) == 4
    assert "Value_flows" not in pristine
    assert len(injected.tables["Value_flows"].records) == 8


@pytest.mark.skipif(not _ACL.exists(), reason="Rockwood corpus not present")
def test_benchmark_separates_baseline_ablation_and_non_accuracy_status():
    result = benchmark_rockwood(read_tables(str(_ACL)))
    assert result["accuracy_claim_allowed"] is False
    assert "NOT_INDEPENDENT_ACCURACY" in result["validation_status"]

    existing = result["runs"]["A_existing_only"]["score"]
    structural = result["runs"]["B_structural_only"]["score"]
    combined = result["runs"]["C_combined"]["score"]
    assert existing["true_positive"] == 1
    assert structural["true_positive"] == combined["true_positive"] == 4
    assert combined["false_positive"] == 0
    assert combined["true_negative"] == 4
    assert set(result["structural_only_wins"]) == {
        "I-ALIAS", "I-AMOUNT", "I-CYCLE"
    }

    assert result["ablations"]["document_chains"]["score"]["true_positive"] == 2
    assert result["ablations"]["relational_twins"]["score"]["true_positive"] == 1
    assert result["ablations"]["cycles"]["score"]["true_positive"] == 1
    # The composition triage and Dempster-Shafer fusion are validated on the same
    # blind set: they recover injected conditions without flagging any control.
    assert result["ablations"]["triage"]["score"]["true_positive"] == 2
    assert result["ablations"]["triage"]["score"]["false_positive"] == 0
    assert result["ablations"]["fusion"]["score"]["true_positive"] == 2
    assert result["ablations"]["fusion"]["score"]["false_positive"] == 0
    assert result["pristine"]["existing_findings"] > 0
    assert result["pristine"]["structural_findings"] > 0
