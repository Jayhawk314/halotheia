# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""Live demo driver: boot the host, let it think, hot-swap the judge, shut down.

Spawns ``python -m noesis.host``, waits for the boot line, lets the loop run a
few cognition cycles, then appends a comment to ``noesis/plugins/judge.py``
(mtime bump -> the watcher hot-swaps the judge live), waits for the reload
line, and terminates. The edit is reverted afterwards.
"""

from __future__ import annotations

import subprocess
import sys
import threading
import time
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
JUDGE = REPO / "noesis" / "plugins" / "judge.py"
MARKER = "\n# hot-swap demo touch\n"


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    original = JUDGE.read_text(encoding="utf-8")
    lines: list[str] = []
    proc = subprocess.Popen(
        [sys.executable, "-u", "-m", "noesis.host"],
        cwd=REPO,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
    )

    def pump() -> None:
        for line in proc.stdout:  # type: ignore[union-attr]
            lines.append(line.rstrip("\n"))

    threading.Thread(target=pump, daemon=True).start()

    def wait_for(needle: str, timeout: float) -> bool:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if any(needle in line for line in lines):
                return True
            time.sleep(0.2)
        return False

    try:
        booted = wait_for("noesis: awake", timeout=45)
        if booted:
            time.sleep(4)  # a few cognition cycles under the original judge
            JUDGE.write_text(original + MARKER, encoding="utf-8")
            swapped = wait_for("reload", timeout=15)
            time.sleep(3)  # a couple of cycles under the swapped judge
        else:
            swapped = False
    finally:
        JUDGE.write_text(original, encoding="utf-8")
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()
        time.sleep(0.5)  # drain the pump thread

    print("\n".join(lines))
    print(f"--- booted: {booted} | hot swap observed: {swapped} ---")
    return 0 if (booted and swapped) else 1


if __name__ == "__main__":
    raise SystemExit(main())
