# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""Hand-run P0 demo: watch a HOLLOW claim poison a composed conclusion.

Run:  python demo.py
Everything here goes through the real spine — ledger, judge, algebra — and leaves
a real JSONL ledger you can open (demo_session.jsonl).
"""

import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")  # Windows consoles default to cp1252

from aletheia import (
    Evidence, Ledger, compose, hash_content, judge_and_record, new_claim,
)

LEDGER_PATH = Path("demo_session.jsonl")
if LEDGER_PATH.exists():
    LEDGER_PATH.unlink()  # fresh demo session each run
ledger = Ledger(LEDGER_PATH)

print("=== aletheia P0 demo: a hollow premise poisons the conclusion ===\n")

# 1. The model actually reads a file. That access is recorded the moment it happens.
config_text = Path("aletheia/claims.py").read_text(encoding="utf-8")
ledger.record_access("file", "aletheia/claims.py", content_hash=hash_content(config_text))

verified = new_claim(
    "model", "claims.py defines the Claim dataclass",
    subject="aletheia/claims.py", relation="defines", obj="Claim",
    confidence_word="confident",
    evidence=(Evidence("file", "aletheia/claims.py", hash_content(config_text)),),
)
ledger.record_claim(verified)
v1 = judge_and_record(verified, ledger)
ledger.commit(verified.id)
print(f"[claim 1] {verified.text!r}")
print(f"          -> {v1.status.upper()} ({v1.tier}): {v1.plain()}\n")

# 2. The model then opines about quality — connected to what we know, but it
#    checked nothing. Fluent, plausible, receipt-free.
hollow = new_claim(
    "model", "claims.py is well tested and ready to ship",
    subject="aletheia/claims.py", relation="quality", obj="ready",
    confidence_word="confident",
)
ledger.record_claim(hollow)
v2 = judge_and_record(hollow, ledger)
print(f"[claim 2] {hollow.text!r}")
print(f"          -> {v2.status.upper()}: {v2.plain()}\n")

# 3. Compose both into the conclusion the model would love to state.
conclusion = compose(
    [(verified, v1), (hollow, v2)],
    conclusion_text="the claims module is verified and ship-ready",
)
print(f"[conclusion] {conclusion.conclusion_text!r}")
print(f"          -> {conclusion.status.upper()}, confidence {conclusion.confidence}")
print(f"          -> {conclusion.plain()}\n")

print("The verified premise did not save the conclusion: one hollow premise")
print(f"annihilates. Receipts live in {LEDGER_PATH} — open it.")
