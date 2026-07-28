# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""host.py — boots a Core, loads every cognition plugin, waits for shutdown.

Run as a module from the repo root:

    python -m noesis.host

The host names no plugin in its own logic; per-plugin config is data in
``host_configs()``. The loop drives itself — observer heartbeat -> gaps ->
proposals -> verdicts -> memory — and the watcher hot-swaps any plugin file
you edit under ``noesis/plugins/`` while it runs.
"""

from __future__ import annotations

import asyncio
import logging
import sys
from pathlib import Path

from uxok import BatchLoadError, Core

_HERE = Path(__file__).resolve().parent
_PLUGIN_DIR = _HERE / "plugins"
_REPO = _HERE.parent
_STATE = _REPO / "state"
_NOT_PLUGINS = {"__init__.py"}


def host_configs() -> dict[str, dict[str, object]]:
    """Per-plugin configuration, validated against each plugin's ``config_schema``."""
    return {
        "workspace": {
            "seed_path": str(_REPO / "seeds" / "materials.json"),
            "save_path": str(_STATE / "graph.json"),
        },
        "memory": {"receipts_path": str(_STATE / "receipts.jsonl")},
        "observer": {"interval_seconds": 0.5},
        # The API organ needs console.anthropic.com credits; the agent organ runs on
        # the claude.ai subscription via the local CLI. Quiet the API one fast.
        "claude_conjecturer": {"max_failures": 1},
        "watcher": {"watch_dir": str(_PLUGIN_DIR)},  # REQUIRED — no default exists
    }


def _boot_sources() -> list[tuple[str, str]]:
    paths = [p for p in sorted(_PLUGIN_DIR.glob("*.py")) if p.name not in _NOT_PLUGINS]
    return [(path.read_text(), str(path)) for path in paths]


async def build_host(core: Core) -> tuple[str, ...]:
    """Load every plugin module; keep the whole graph or nothing."""
    try:
        return await core.load_plugins(_boot_sources())
    except BatchLoadError as e:
        for name in reversed(e.installed):
            await core.unregister_plugin(name)
        raise


async def main() -> None:
    logging.basicConfig(
        stream=sys.stderr,
        level=logging.WARNING,
        format="%(asctime)s %(levelname)-8s %(name)s: %(message)s",
    )
    async with Core(capability_access="sealed", plugin_configs=host_configs()) as core:
        loaded = await build_host(core)
        print(f"noesis: awake with {len(loaded)} organs: {', '.join(loaded)}")  # noqa: T201
        print("edit any file in noesis/plugins/ to hot-swap it — Ctrl-C to sleep")  # noqa: T201
        shutdown = await core.get_capability("shutdown_handling")
        await shutdown.wait_for_shutdown()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        sys.exit(0)
