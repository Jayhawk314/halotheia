# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""noesis.mcp — drive the noesi audit engine from an AI agent over MCP.

``tools`` holds the pure, JSON-returning tool functions (testable with no SDK and
no network for the local ones). ``server`` wraps them as an MCP server via the
optional ``mcp`` package. The agent plans (set materiality/thresholds), executes
(run the engagement), reviews (list/get findings), evaluates (dispose each), and
concludes (summary of differences) — while the deterministic engine seals every
verdict and states every refusal.
"""

from noesis.mcp import tools

__all__ = ["tools"]
