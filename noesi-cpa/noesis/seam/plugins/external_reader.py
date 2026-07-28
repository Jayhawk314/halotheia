# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""BLANK organ: adapt a sibling repository's native checker to uxok events."""

from __future__ import annotations

import asyncio
import logging

from uxok import ConfigField, Plugin

from noesis.seam.external import run_external
from noesis.seam.verdict import SeamVerdict


logger = logging.getLogger(__name__)


class RepositoryAdapter(Plugin):
    """Run one isolated GRID, SEC, CHEM, or SILICON check."""

    def __init__(self) -> None:
        super().__init__(
            name="repository_adapter",
            provides={"seam_candidates"},
            events_published={
                "seam.stream_start",
                "seam.candidate",
                "seam.adapter_error",
                "seam.stream_end",
            },
            config_schema={
                "domain": ConfigField(
                    str, "grid", "external checker: grid, sec, chem, or silicon"
                ),
                "repo_root": ConfigField(str, "", "sibling repository root (blank = discover)"),
                "mode": ConfigField(
                    str,
                    "fixture",
                    "grid: fixture/pipeline_fixture/files; sec: fixture/path; "
                    "chem: fixture/pair; silicon: fixture/fidelity_files/"
                    "dp_gds/material_pair",
                ),
                "egrid_path": ConfigField(str, "", "real GRID eGRID workbook"),
                "eia923_path": ConfigField(str, "", "real GRID EIA-923 workbook"),
                "target_path": ConfigField(str, "", "SEC file or directory to scan"),
                "material_a": ConfigField(str, "", "CHEM pair's first material"),
                "material_b": ConfigField(str, "", "CHEM pair's second material"),
                "material_domain": ConfigField(
                    str, "", "CHEM bridge domain (blank = native auto-resolution)"
                ),
                "role": ConfigField(str, "", "CHEM application role"),
                "electrolyte": ConfigField(str, "", "CHEM electrolyte context"),
                "voltage_context": ConfigField(str, "", "CHEM voltage context"),
                "coating": ConfigField(str, "", "CHEM protective coating"),
                "processing_route": ConfigField(str, "", "CHEM processing route"),
                "compatibilizer": ConfigField(str, "", "CHEM compatibilizer"),
                "interface_type": ConfigField(str, "", "CHEM interface type"),
                "environment": ConfigField(str, "", "CHEM operating environment"),
                "temperature_C": ConfigField(float, 25.0, "CHEM operating temperature"),
                "md_verify": ConfigField(bool, False, "request CHEM MD verification"),
                "verilog_path": ConfigField(str, "", "SILICON gate Verilog artifact"),
                "def_path": ConfigField(str, "", "SILICON routed DEF artifact"),
                "spef_path": ConfigField(str, "", "SILICON SPEF artifact"),
                "lef_path": ConfigField(str, "", "SILICON optional LEF artifact"),
                "vcd_path": ConfigField(str, "", "SILICON optional VCD artifact"),
                "agree_threshold": ConfigField(
                    float, 0.75, "SILICON cross-view agreement threshold"
                ),
                "gds_path": ConfigField(str, "", "SILICON GDS artifact"),
                "gds_layer": ConfigField(int, 13, "SILICON GDS layer"),
                "gds_distance": ConfigField(
                    float, 700.0, "SILICON coloring distance in database units"
                ),
                "gds_design": ConfigField(str, "", "SILICON design label"),
                "gds_cell": ConfigField(str, "", "SILICON optional GDS cell"),
                "gds_flatten": ConfigField(
                    bool, False, "include SILICON GDS hierarchy"
                ),
                "gds_force_flat": ConfigField(
                    bool, False, "force SILICON non-hierarchical flattened solver"
                ),
                "material_context": ConfigField(
                    str, "", "comma-separated SILICON semiconductor context"
                ),
                "year": ConfigField(int, 2023, "GRID source year"),
                "tolerance": ConfigField(float, 0.02, "GRID relative discrepancy tolerance"),
                "discover_crosswalk": ConfigField(
                    bool, True, "run GRID facility crosswalk discovery"
                ),
                "sheaf": ConfigField(bool, True, "run GRID global sheaf audit"),
                "timeout": ConfigField(float, 30.0, "child checker timeout in seconds"),
            },
        )
        self._done = False

    async def on_start(self) -> None:
        await self.register_hook("seam.repository_scan", self._scan)
        if not self._done:
            self.hook("seam.repository_scan", at_tick=self.core.tick + 1)

    async def get_state(self) -> dict:
        return {"done": self._done}

    async def restore_state(self, state: dict) -> None:
        self._done = bool(state.get("done", False))

    async def _scan(self) -> None:
        if self._done:
            return
        self._done = True
        domain = self.config("domain").strip().lower()
        repo = self.config("repo_root").strip() or None
        mode = self.config("mode").strip().lower()
        request = {"mode": mode}
        if domain == "grid":
            request.update(
                {
                    "year": self.config("year"),
                    "tolerance": self.config("tolerance"),
                    "discover_crosswalk": self.config("discover_crosswalk"),
                    "sheaf": self.config("sheaf"),
                }
            )
            if mode == "files":
                request["egrid_path"] = self.config("egrid_path")
                request["eia923_path"] = self.config("eia923_path")
        elif domain == "sec" and mode == "path":
            request["target_path"] = self.config("target_path")
        elif domain == "chem" and mode == "pair":
            request.update(
                {
                    "material_a": self.config("material_a"),
                    "material_b": self.config("material_b"),
                    "temperature_C": self.config("temperature_C"),
                    "md_verify": self.config("md_verify"),
                }
            )
            material_domain = self.config("material_domain").strip()
            if material_domain:
                request["domain"] = material_domain
            for option in (
                "role",
                "electrolyte",
                "voltage_context",
                "coating",
                "processing_route",
                "compatibilizer",
                "interface_type",
                "environment",
            ):
                item = self.config(option).strip()
                if item:
                    request[option] = item
        elif domain == "silicon":
            if mode == "fidelity_files":
                request.update(
                    {
                        "verilog_path": self.config("verilog_path"),
                        "def_path": self.config("def_path"),
                        "spef_path": self.config("spef_path"),
                        "agree_threshold": self.config("agree_threshold"),
                    }
                )
                for option in ("lef_path", "vcd_path"):
                    item = self.config(option).strip()
                    if item:
                        request[option] = item
            elif mode == "dp_gds":
                request.update(
                    {
                        "gds_path": self.config("gds_path"),
                        "layer": self.config("gds_layer"),
                        "distance": self.config("gds_distance"),
                        "flatten": self.config("gds_flatten"),
                        "force_flat": self.config("gds_force_flat"),
                    }
                )
                design = self.config("gds_design").strip()
                cell = self.config("gds_cell").strip()
                if design:
                    request["design"] = design
                if cell:
                    request["cell"] = cell
            elif mode == "material_pair":
                request.update(
                    {
                        "material_a": self.config("material_a"),
                        "material_b": self.config("material_b"),
                        "context": [
                            item.strip()
                            for item in self.config("material_context").split(",")
                            if item.strip()
                        ],
                    }
                )
        await self.emit("seam.stream_start", {"domain": domain, "mode": mode})
        try:
            result = await asyncio.to_thread(
                run_external,
                domain,
                repo,
                request=request,
                timeout=self.config("timeout"),
            )
        except Exception as exc:  # boundary: external repository can fail arbitrarily
            logger.exception("repository seam adapter failed")
            reason = f"{type(exc).__name__}: {exc}"
            failure = SeamVerdict(
                domain=domain or "unknown",
                key=("repository_adapter", mode or "unknown"),
                verdict="ERROR",
                policy="noesis.repository-adapter.v1",
                sources=(),
                reason=reason,
                evidence={"request": request, "repo_root": str(repo or "")},
            )
            # Configuration and boundary failures are verdict candidates too:
            # the fixed ledger must make them durable before the stream closes.
            await self.emit("seam.candidate", failure.to_dict())
            await self.emit(
                "seam.adapter_error",
                {"domain": domain, "error": reason},
            )
            await self.emit(
                "seam.stream_end",
                {"domain": domain, "mode": mode, "records": 0, "failed": True},
            )
            return

        for verdict in result.verdicts:
            await self.emit("seam.candidate", verdict.to_dict())
        await self.emit(
            "seam.stream_end",
            {
                "domain": domain,
                "mode": mode,
                "records": len(result.verdicts),
                "failed": False,
                "repo": str(result.repo),
                "repo_checker": result.repo_checker,
            },
        )
