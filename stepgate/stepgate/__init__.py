"""stepgate — enforce that a step happened before an action, with proof.

A tiny, zero-dependency gate. Declare that an action requires certain steps to be
completed first; record steps as they happen (with evidence); then check the
action:

    AUTHORIZE  every required step recorded and passing
    HOLD       a required step hasn't happened yet
    BLOCK      a required step was recorded as FAILED

Every record and decision is sealed into an append-only, hash-chained ledger, so
the audit trail is tamper-evident. Pure Python stdlib — no numpy, no models, no
network. Microseconds per check.

    gate = StepGate("audit.jsonl")
    gate.require("deploy", ["tests_passed", "reviewed"])
    gate.record("tests_passed", evidence="CI #4823: 312 passed")
    gate.check("deploy")                 # HOLD — awaiting: reviewed
    gate.record("reviewed", evidence="approved by alice")
    gate.check("deploy")                 # AUTHORIZE
    gate.verify()                        # True — ledger intact
"""

from __future__ import annotations

import functools
import hashlib
import json
import time
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Any, Callable, Iterable

__all__ = ["StepGate", "Outcome", "Decision", "Blocked"]

_ZERO = "0" * 64


class Outcome(Enum):
    AUTHORIZE = "AUTHORIZE"   # all required steps done and passing
    HOLD = "HOLD"             # a required step hasn't happened yet
    BLOCK = "BLOCK"           # a required step was recorded as FAILED


@dataclass(frozen=True)
class Decision:
    action: str
    outcome: Outcome
    missing: tuple[str, ...] = ()
    failed: tuple[str, ...] = ()
    reason: str = ""

    @property
    def authorized(self) -> bool:
        return self.outcome is Outcome.AUTHORIZE


class Blocked(Exception):
    """Raised by an enforcing ``guard`` when an action is not AUTHORIZED."""

    def __init__(self, decision: Decision) -> None:
        self.decision = decision
        super().__init__(f"{decision.outcome.value}: {decision.reason}")


def _hash(obj: Any) -> str:
    return hashlib.sha256(
        json.dumps(obj, sort_keys=True, ensure_ascii=False).encode("utf-8")
    ).hexdigest()


class StepGate:
    """A configurable precondition gate over a tamper-evident ledger."""

    def __init__(self, ledger_path: str | Path | None = None) -> None:
        self._path = Path(ledger_path) if ledger_path else None
        self._required: dict[str, tuple[str, ...]] = {}
        self._steps: dict[str, bool] = {}   # step name -> passed?
        self._chain: list[dict[str, Any]] = []
        self._prev = _ZERO
        self._rehydrate()

    # ---- configure ----

    def require(self, action: str, steps: Iterable[str]) -> None:
        """Declare that `action` may proceed only once every step is recorded."""
        self._required[action] = tuple(steps)

    # ---- record what happened ----

    def record(self, step: str, *, ok: bool = True, evidence: str | None = None) -> None:
        """Record that `step` occurred (ok=False marks it FAILED). Evidence is
        hashed into the ledger, not stored, so the receipt is tamper-evident
        without retaining the payload."""
        self._steps[step] = ok
        self._append({
            "type": "step", "step": step, "ok": ok,
            "evidence_sha256": _hash(evidence) if evidence is not None else None,
        })

    # ---- gate an action ----

    def check(self, action: str) -> Decision:
        """AUTHORIZE / HOLD / BLOCK `action`, and seal the decision."""
        required = self._required.get(action, ())
        missing = tuple(s for s in required if s not in self._steps)
        failed = tuple(s for s in required if self._steps.get(s) is False)
        if failed:
            decision = Decision(action, Outcome.BLOCK, missing, failed,
                                f"required step(s) failed: {', '.join(failed)}")
        elif missing:
            decision = Decision(action, Outcome.HOLD, missing, failed,
                                f"awaiting step(s): {', '.join(missing)}")
        else:
            decision = Decision(action, Outcome.AUTHORIZE, reason="all required steps satisfied")
        self._append({
            "type": "decision", "action": action, "outcome": decision.outcome.value,
            "missing": list(missing), "failed": list(failed),
        })
        return decision

    # ---- render a checklist (turn a HOLD into a next step, not a wall) ----

    def progress(self, action: str) -> dict[str, list[str]]:
        """What's done, what's left, what failed — for showing the user a
        checklist instead of a bare 'denied'."""
        required = self._required.get(action, ())
        return {
            "required": list(required),
            "done": [s for s in required if self._steps.get(s) is True],
            "remaining": [s for s in required if s not in self._steps],
            "failed": [s for s in required if self._steps.get(s) is False],
        }

    # ---- apply it to an existing function with one line ----

    def guard(
        self, action: str, *, requires: Iterable[str] | None = None,
        mode: str = "enforce", on_blocked: Callable[[Decision], Any] | None = None,
    ) -> Callable:
        """Decorator: gate a function on `action`.

        mode="observe": always run the function, but seal the verdict — roll out
        safely and watch the ledger for what *would* have been blocked before you
        enforce. mode="enforce": on a non-AUTHORIZE verdict, call ``on_blocked``
        with the Decision (if given) instead of the function, else raise ``Blocked``.
        """
        if requires is not None:
            self.require(action, requires)
        if mode not in ("observe", "enforce"):
            raise ValueError("mode must be 'observe' or 'enforce'")

        def decorator(fn: Callable) -> Callable:
            @functools.wraps(fn)
            def wrapper(*args: Any, **kwargs: Any) -> Any:
                decision = self.check(action)
                if decision.authorized or mode == "observe":
                    return fn(*args, **kwargs)
                if on_blocked is not None:
                    return on_blocked(decision)
                raise Blocked(decision)
            return wrapper

        return decorator

    # ---- audit ----

    def verify(self) -> bool:
        """Re-derive the hash chain; any tampering breaks it."""
        prev = _ZERO
        for entry in self._chain:
            body = {k: v for k, v in entry.items() if k != "entry_hash"}
            if body.get("prev_hash") != prev or _hash(body) != entry.get("entry_hash"):
                return False
            prev = entry["entry_hash"]
        return True

    @property
    def ledger(self) -> list[dict[str, Any]]:
        return list(self._chain)

    # ---- internals ----

    def _append(self, entry: dict[str, Any]) -> None:
        entry = {**entry, "ts": time.time(), "prev_hash": self._prev}
        entry["entry_hash"] = _hash(entry)
        self._chain.append(entry)
        self._prev = entry["entry_hash"]
        if self._path is not None:
            with self._path.open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(entry, ensure_ascii=False) + "\n")

    def _rehydrate(self) -> None:
        """Rebuild recorded steps from a persisted ledger (requirements are
        re-declared each run — they're config, not state)."""
        if self._path is None or not self._path.exists():
            return
        for line in self._path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            entry = json.loads(line)
            self._chain.append(entry)
            self._prev = entry["entry_hash"]
            if entry.get("type") == "step":
                self._steps[entry["step"]] = entry.get("ok", True)
