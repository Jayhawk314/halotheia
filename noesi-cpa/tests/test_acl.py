# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""Tests for the read-only ACL layout + FIL reader.

Deterministic tests run on a small committed fixture. An additional oracle test
reproduces DigiLink's saved 59-row outlier table and cross-checks every
decodable cell against ACL's own JSON export — it is skipped when the (gitignored)
publisher corpus is not present locally.
"""

from __future__ import annotations

import glob
import json
from datetime import date
from pathlib import Path

import pytest

from noesis.audit.acl import (
    AclLayoutError,
    parse_layout,
    read_fil,
    read_parameters,
    read_table,
)

_FIX = Path(__file__).parent / "fixtures"
_CORPUS = Path("data/external/audit/acl_sample/extracted/ACL_DigiLink_Travel/"
               "ACL_DigiLink_Travel_files")


def test_parse_layout_reads_header_fields_and_log() -> None:
    layout = parse_layout((_FIX / "acl_mini.layout").read_text(encoding="ascii"))
    assert layout.record_length == 39 and layout.encoding == "ASCII"
    assert layout.source_fil == "acl_mini.fil"
    assert [f.name for f in layout.fields] == [
        "id", "vendor", "amount", "txn_date", "active", "C_native"]
    assert any("EXTRACT" in line for line in layout.log)  # provenance preserved


def test_read_fil_decodes_text_types_and_refuses_native() -> None:
    tbl = read_table(_FIX / "acl_mini.layout")
    assert len(tbl.records) == 2
    r0 = tbl.records[0]
    assert r0["id"] == "A001"
    assert r0["vendor"] == "Acme"
    assert r0["amount"] == 100.00
    assert r0["txn_date"] == date(2020, 1, 15)
    assert r0["active"] is True
    assert tbl.records[1]["active"] is False
    # The native ACL-binary column is refused, not fabricated.
    assert r0["C_native"] is None
    assert tbl.refused_fields == ("C_native",)
    assert tbl.coverage["records"] == 2
    assert "C_native" in tbl.coverage["fields_refused"]


def test_refuses_unknown_encoding() -> None:
    text = (_FIX / "acl_mini.layout").read_text(encoding="ascii").replace("ASCII", "EBCDIC")
    with pytest.raises(AclLayoutError, match="encoding"):
        parse_layout(text)


def test_refuses_size_not_a_whole_number_of_records() -> None:
    layout = parse_layout((_FIX / "acl_mini.layout").read_text(encoding="ascii"))
    bad = _FIX / "acl_mini.fil"
    raw = bad.read_bytes()[:-3]  # truncate mid-record
    tmp = bad.with_name("acl_bad.fil")
    tmp.write_bytes(raw)
    try:
        with pytest.raises(AclLayoutError, match="whole number"):
            read_fil(tmp, layout)
    finally:
        tmp.unlink()


def test_missing_record_length_header_is_refused() -> None:
    with pytest.raises(AclLayoutError, match="RECORD_LENGTH"):
        parse_layout("FILE_NAME 'x.fil'\nid ASCII 1 4\n")


def test_read_parameters_handles_missing_and_malformed(tmp_path) -> None:
    assert read_parameters(tmp_path / "nope.parameter") == {}
    bad = tmp_path / "bad.parameter"
    bad.write_text("not json", encoding="ascii")
    assert read_parameters(bad) == {}
    good = tmp_path / ".parameter"
    good.write_text('{"parameters":[{"varName":"v_Min_Threshold"}]}', encoding="ascii")
    assert read_parameters(good)["var_names"] == ["v_Min_Threshold"]


@pytest.mark.skipif(not _CORPUS.exists(), reason="ACL sample corpus not present locally")
def test_digilink_outlier_oracle_reproduced() -> None:
    base = _CORPUS / "Results/TNE03_Outlier_Exp_Category/TNE03_Outlier_Exp_Category.layout"
    tbl = read_table(base)
    assert len(tbl.records) == 59  # DigiLink's saved outlier selection
    # The supplied procedure parameters and command log ride along for receipts.
    assert tbl.parameters["var_names"] == [
        "v_Start_Date", "v_End_Date", "v_Min_Threshold", "v_Num_Std_Dev_From_Mean"]
    assert any("EXTRACT" in line for line in tbl.procedure_log)

    oracle_path = glob.glob(str(
        _CORPUS / "dv_temp/TNE03_Outlier_Exp_Category/tabledata/*.JSON"))[0]
    oracle = json.load(open(oracle_path, encoding="latin-1"))
    assert oracle["lastRecNo"] == "59"

    decodable = [f.output_name for f in tbl.layout.decodable_fields]
    native = set(tbl.refused_fields)
    # We decode exactly the non-native columns ACL exported.
    assert set(decodable) == set(oracle["columns"]) - native

    for rec, orow in zip(tbl.records, oracle["data"]):
        for name in decodable:
            ov, mv = orow.get(name), rec.get(name)
            if isinstance(ov, (int, float)) and not isinstance(ov, bool):
                assert mv is not None and round(float(ov), 4) == round(float(mv), 4)
            elif hasattr(mv, "isoformat"):
                assert mv.isoformat() == str(ov).strip()
            else:
                got = None if mv is None else str(mv).strip()
                want = None if ov is None else str(ov).strip()
                assert got == want
    # Native ACL-binary computed columns are refused across the whole table.
    assert native == {"C_Trans_Amt", "C_Trans_Amt_Variance", "C_Lower_Outlier_Bound",
                      "C_Upper_Outlier_Bound", "C_Mean_Trans_Amt"}


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-q"]))
