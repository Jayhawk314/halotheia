# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""server — expose the noesi-cpa audit engine as an MCP server.

(The product is noesi-cpa; the Python package is still imported as ``noesis``.)
Needs the optional ``mcp`` package:  pip install -e .[mcp]

Run it directly (stdio transport):

    python -m noesis.mcp.server

Register it with Claude Code:

    claude mcp add noesi-cpa -- python -m noesis.mcp.server

Then an agent can call nine tools: list_engagements, run_engagement,
list_findings, get_finding, dispose_finding, summary_of_audit_differences,
audit_gl_file, verify_trail, screen_company. Every result is JSON; every verdict
carries a content-addressed receipt and the engine states what it refused to conclude.
"""

from __future__ import annotations

from noesis.mcp import tools

try:
    from mcp.server.fastmcp import FastMCP
except ImportError as exc:  # pragma: no cover — optional dependency
    raise SystemExit(
        "the MCP server needs the 'mcp' package:  pip install -e .[mcp]\n"
        f"(import error: {exc})"
    )

mcp = FastMCP("noesi-cpa")

# Thin wrappers so FastMCP derives each tool's schema from the type hints and
# docstrings; the real logic lives in noesis.mcp.tools.


@mcp.tool()
def list_engagements() -> dict:
    """List the audit engagements available and how many findings each holds."""
    return tools.list_engagements()


@mcp.tool()
def run_engagement(materiality: float = 0.0, overbill_tol: float = 0.02,
                   dup_window: int = 14, benford_marginal: float = 0.015) -> dict:
    """Run every procedure under these levers and return the summary, the Summary
    of Audit Differences, all findings (compact), and what was refused.

    materiality: overall materiality ($); clearly-trivial is 5% of it.
    overbill_tol: voucher-vs-PO tolerance (fraction). dup_window: days.
    benford_marginal: first-digit MAD above which conformity is a nonconformity.
    """
    return tools.run_engagement(materiality, overbill_tol, dup_window, benford_marginal)


@mcp.tool()
def list_findings(engagement: str = "", verdict: str = "",
                  undisposed_only: bool = False, materiality: float = 0.0) -> dict:
    """Filter findings by engagement, verdict (CLASH/TENSION/ORPHAN/AGREE), or
    undisposed-only, for focused review."""
    return tools.list_findings(engagement or None, verdict or None, undisposed_only, materiality)


@mcp.tool()
def get_finding(finding_id: str, materiality: float = 0.0) -> dict:
    """Full detail for one finding: evidence, sources, parameters, full receipt."""
    return tools.get_finding(finding_id, materiality)


@mcp.tool()
def dispose_finding(finding_id: str, status: str, note: str = "") -> dict:
    """Record the auditor's judgment on a finding. status: undisposed, cleared,
    unadjusted, adjusted, waived, follow_up. 'unadjusted' accumulates on the SAD."""
    return tools.dispose_finding(finding_id, status, note)


@mcp.tool()
def summary_of_audit_differences(materiality: float) -> dict:
    """Aggregate unadjusted misstatements and conclude against materiality."""
    return tools.summary_of_audit_differences(materiality)


@mcp.tool()
def audit_gl_file(path: str, fye: str = "") -> dict:
    """Ingest and audit a real client GL/TB CSV: detect columns, run supported
    procedures, refuse the rest, return sealed findings + coverage. fye=YYYY-MM-DD."""
    return tools.audit_gl_file(path, fye)


@mcp.tool()
def verify_trail() -> dict:
    """Verify the tamper-evident decision log (dispositions): intact or where broken."""
    return tools.verify_trail()


@mcp.tool()
def screen_company(ticker: str, fy: int) -> dict:
    """Forensic-screen a public company from live SEC EDGAR filings (Beneish M,
    Altman Z''). A flag is advisory, never a conviction; missing inputs refuse."""
    return tools.screen_company(ticker, fy)


def main() -> int:
    mcp.run()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
