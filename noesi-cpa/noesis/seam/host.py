# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""Run a sibling repository's native checker through the living seam ledger.

    python -m noesis.seam.host --domain grid
    python -m noesis.seam.host --domain sec
    python -m noesis.seam.host --domain chem
    python -m noesis.seam.host --domain silicon
"""

from __future__ import annotations

import argparse
import asyncio
from collections import Counter
from pathlib import Path
import sys

from uxok import Core, Plugin, event

from noesis.seam.plugins.external_reader import RepositoryAdapter
from noesis.seam.plugins.ledger import SeamLedger


_STATE = Path(__file__).resolve().parents[2] / "state"


class Reporter(Plugin):
    def __init__(self, done: asyncio.Event) -> None:
        super().__init__(name="seam_reporter")
        self.done = done
        self.counts: Counter = Counter()
        self.error: str | None = None
        self.summary: dict = {}

    @event("seam.verdict")
    async def _on_verdict(self, ev) -> None:  # noqa: ANN001
        verdict = ev.data["verdict"]
        self.counts[verdict] += 1
        if verdict != "AGREE":
            score = ev.data.get("score")
            score_text = "" if score is None else f" score={score:.4g}"
            print(  # noqa: T201
                f"{verdict:<9} {ev.data['domain']}:{tuple(ev.data['key'])}"
                f"{score_text} -- {ev.data.get('reason', '')}"
            )

    @event("seam.adapter_error")
    async def _on_error(self, ev) -> None:  # noqa: ANN001
        self.error = ev.data["error"]
        print(f"ADAPTER ERROR: {self.error}")  # noqa: T201

    @event("seam.ledger_end")
    async def _on_end(self, ev) -> None:  # noqa: ANN001
        self.summary = dict(ev.data)
        self.done.set()


async def run(
    domain: str = "grid",
    *,
    repo_root: str = "",
    mode: str = "fixture",
    egrid_path: str = "",
    eia923_path: str = "",
    target_path: str = "",
    material_a: str = "",
    material_b: str = "",
    material_domain: str = "",
    role: str = "",
    electrolyte: str = "",
    voltage_context: str = "",
    coating: str = "",
    processing_route: str = "",
    compatibilizer: str = "",
    interface_type: str = "",
    environment: str = "",
    temperature_C: float = 25.0,
    md_verify: bool = False,
    verilog_path: str = "",
    def_path: str = "",
    spef_path: str = "",
    lef_path: str = "",
    vcd_path: str = "",
    agree_threshold: float = 0.75,
    gds_path: str = "",
    gds_layer: int = 13,
    gds_distance: float = 700.0,
    gds_design: str = "",
    gds_cell: str = "",
    gds_flatten: bool = False,
    gds_force_flat: bool = False,
    material_context: str = "",
    year: int = 2023,
    tolerance: float = 0.02,
    discover_crosswalk: bool = True,
    sheaf: bool = True,
    receipts_path: str | Path | None = None,
    timeout: float = 60.0,
) -> dict:
    done = asyncio.Event()
    path = Path(receipts_path) if receipts_path else _STATE / "seam_receipts.jsonl"
    configs = {
        "repository_adapter": {
            "domain": domain,
            "repo_root": repo_root,
            "mode": mode,
            "egrid_path": egrid_path,
            "eia923_path": eia923_path,
            "target_path": target_path,
            "material_a": material_a,
            "material_b": material_b,
            "material_domain": material_domain,
            "role": role,
            "electrolyte": electrolyte,
            "voltage_context": voltage_context,
            "coating": coating,
            "processing_route": processing_route,
            "compatibilizer": compatibilizer,
            "interface_type": interface_type,
            "environment": environment,
            "temperature_C": temperature_C,
            "md_verify": md_verify,
            "verilog_path": verilog_path,
            "def_path": def_path,
            "spef_path": spef_path,
            "lef_path": lef_path,
            "vcd_path": vcd_path,
            "agree_threshold": agree_threshold,
            "gds_path": gds_path,
            "gds_layer": gds_layer,
            "gds_distance": gds_distance,
            "gds_design": gds_design,
            "gds_cell": gds_cell,
            "gds_flatten": gds_flatten,
            "gds_force_flat": gds_force_flat,
            "material_context": material_context,
            "year": year,
            "tolerance": tolerance,
            "discover_crosswalk": discover_crosswalk,
            "sheaf": sheaf,
            "timeout": max(1.0, timeout - 1.0),
        },
        "seam_ledger": {"receipts_path": str(path)},
    }
    async with Core(plugin_configs=configs) as core:
        reporter = Reporter(done)
        for plugin in (RepositoryAdapter(), SeamLedger(), reporter):
            await core.register_plugin(plugin)
        await asyncio.wait_for(done.wait(), timeout=timeout)
    result = dict(reporter.summary)
    result["counts"] = dict(reporter.counts)
    result["error"] = reporter.error
    result["receipts_path"] = str(path)
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="host a KOMPOSOS seam checker")
    parser.add_argument(
        "--domain", choices=("grid", "sec", "chem", "silicon"), default="grid"
    )
    parser.add_argument("--repo-root", default="")
    parser.add_argument(
        "--mode",
        choices=(
            "fixture",
            "pipeline_fixture",
            "files",
            "path",
            "pair",
            "fidelity_files",
            "dp_gds",
            "material_pair",
        ),
        default="fixture",
    )
    parser.add_argument("--egrid", default="", help="eGRID workbook for GRID files mode")
    parser.add_argument("--eia923", default="", help="EIA-923 workbook for GRID files mode")
    parser.add_argument("--target", default="", help="file/directory for SEC path mode")
    parser.add_argument("--material-a", default="", help="first material for CHEM pair mode")
    parser.add_argument("--material-b", default="", help="second material for CHEM pair mode")
    parser.add_argument(
        "--material-domain",
        default="",
        help="CHEM bridge domain (blank lets the native workflow resolve it)",
    )
    parser.add_argument("--role", default="", help="CHEM application role")
    parser.add_argument("--electrolyte", default="", help="CHEM electrolyte context")
    parser.add_argument("--voltage-context", default="", help="CHEM voltage context")
    parser.add_argument("--coating", default="", help="CHEM protective coating")
    parser.add_argument("--processing-route", default="", help="CHEM processing route")
    parser.add_argument("--compatibilizer", default="", help="CHEM compatibilizer")
    parser.add_argument("--interface-type", default="", help="CHEM interface type")
    parser.add_argument("--environment", default="", help="CHEM operating environment")
    parser.add_argument("--temperature-c", type=float, default=25.0)
    parser.add_argument("--md-verify", action="store_true")
    parser.add_argument("--verilog", dest="verilog_path", default="")
    parser.add_argument("--def", dest="def_path", default="")
    parser.add_argument("--spef", dest="spef_path", default="")
    parser.add_argument("--lef", dest="lef_path", default="")
    parser.add_argument("--vcd", dest="vcd_path", default="")
    parser.add_argument("--agree-threshold", type=float, default=0.75)
    parser.add_argument("--gds", dest="gds_path", default="")
    parser.add_argument("--layer", dest="gds_layer", type=int, default=13)
    parser.add_argument("--distance", dest="gds_distance", type=float, default=700.0)
    parser.add_argument("--design", dest="gds_design", default="")
    parser.add_argument("--cell", dest="gds_cell", default="")
    parser.add_argument("--flatten", dest="gds_flatten", action="store_true")
    parser.add_argument("--force-flat", dest="gds_force_flat", action="store_true")
    parser.add_argument(
        "--context",
        action="append",
        default=[],
        help="SILICON material context item; repeat for multiple materials",
    )
    parser.add_argument("--year", type=int, default=2023)
    parser.add_argument("--tolerance", type=float, default=0.02)
    parser.add_argument("--no-crosswalk", action="store_true")
    parser.add_argument("--no-sheaf", action="store_true")
    parser.add_argument("--timeout", type=float, default=60.0)
    args = parser.parse_args(argv)
    result = asyncio.run(
        run(
            args.domain,
            repo_root=args.repo_root,
            mode=args.mode,
            egrid_path=args.egrid,
            eia923_path=args.eia923,
            target_path=args.target,
            material_a=args.material_a,
            material_b=args.material_b,
            material_domain=args.material_domain,
            role=args.role,
            electrolyte=args.electrolyte,
            voltage_context=args.voltage_context,
            coating=args.coating,
            processing_route=args.processing_route,
            compatibilizer=args.compatibilizer,
            interface_type=args.interface_type,
            environment=args.environment,
            temperature_C=args.temperature_c,
            md_verify=args.md_verify,
            verilog_path=args.verilog_path,
            def_path=args.def_path,
            spef_path=args.spef_path,
            lef_path=args.lef_path,
            vcd_path=args.vcd_path,
            agree_threshold=args.agree_threshold,
            gds_path=args.gds_path,
            gds_layer=args.gds_layer,
            gds_distance=args.gds_distance,
            gds_design=args.gds_design,
            gds_cell=args.gds_cell,
            gds_flatten=args.gds_flatten,
            gds_force_flat=args.gds_force_flat,
            material_context=",".join(args.context),
            year=args.year,
            tolerance=args.tolerance,
            discover_crosswalk=not args.no_crosswalk,
            sheaf=not args.no_sheaf,
            timeout=args.timeout,
        )
    )
    print(  # noqa: T201
        f"seam: {result.get('counts', {})}; receipts in {result['receipts_path']}"
    )
    return 1 if result.get("error") else 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        sys.exit(0)
