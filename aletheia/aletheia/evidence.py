# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""Evidence pointers: what allegedly backs a claim. GRAMMAR.md section 4.

An Evidence object never proves anything by itself — it only *resolves* (or fails to)
against the session ledger's access events. Resolution logic lives in the judge.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass

EVIDENCE_KINDS = ("file", "command", "url", "tool_call", "committed_claim")

# Kinds that name an artifact which must have an access event to resolve.
ARTIFACT_KINDS = ("file", "command", "url", "tool_call")


@dataclass(frozen=True)
class Evidence:
    kind: str
    locator: str
    content_hash: str | None = None
    access_event_id: str | None = None

    def __post_init__(self) -> None:
        if self.kind not in EVIDENCE_KINDS:
            raise ValueError(f"unknown evidence kind {self.kind!r}; expected one of {EVIDENCE_KINDS}")
        if not self.locator:
            raise ValueError("evidence needs a locator")

    def to_dict(self) -> dict:
        return {
            "kind": self.kind,
            "locator": self.locator,
            "content_hash": self.content_hash,
            "access_event_id": self.access_event_id,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "Evidence":
        return cls(
            kind=data["kind"],
            locator=data["locator"],
            content_hash=data.get("content_hash"),
            access_event_id=data.get("access_event_id"),
        )


def hash_content(content: bytes | str) -> str:
    """sha256 of what was actually seen, prefixed so the algorithm is self-describing."""
    if isinstance(content, str):
        content = content.encode("utf-8")
    return "sha256:" + hashlib.sha256(content).hexdigest()
