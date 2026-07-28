# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""Shim: the honesty MCP server now lives at `halotheia.honesty_server`.

Kept so existing references still run. Prefer:
    python -m halotheia.honesty_server --ledger sessions/honesty.jsonl
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from halotheia.honesty_server import build_server, decision_payload, main  # noqa: F401

if __name__ == "__main__":
    main()
