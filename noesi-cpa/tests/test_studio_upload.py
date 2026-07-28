# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""Tests for local Audit Studio uploads."""

from __future__ import annotations

import hashlib

import pytest

from noesis.audit import studio


def test_store_upload_is_local_content_addressed_and_registered(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(studio, "_UPLOADS", tmp_path / "uploads")
    monkeypatch.setattr(studio, "_GL_FILES", [])
    payload = b"Account,Amount\n1000,10\n2000,-10\n"

    result = studio._store_upload("client-ledger.csv", payload)
    target = studio._UPLOADS / result["stored_as"]
    assert target.read_bytes() == payload
    assert result["sha256"] == hashlib.sha256(payload).hexdigest()
    assert studio._GL_FILES == [str(target.resolve())]

    studio._store_upload("client-ledger.csv", payload)
    assert studio._GL_FILES == [str(target.resolve())]


def test_store_upload_rejects_non_csv_and_empty(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(studio, "_UPLOADS", tmp_path / "uploads")
    monkeypatch.setattr(studio, "_GL_FILES", [])
    with pytest.raises(ValueError, match="CSV"):
        studio._store_upload("ledger.xlsx", b"not a csv")
    with pytest.raises(ValueError, match="empty"):
        studio._store_upload("ledger.csv", b"")
