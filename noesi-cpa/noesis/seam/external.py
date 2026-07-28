# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""Parent-side subprocess bridge for sibling KOMPOSOS repositories."""

from __future__ import annotations

from dataclasses import dataclass
import json
import math
import os
from pathlib import Path
import subprocess
import sys

from noesis.seam.verdict import SeamVerdict


PROTOCOL = "noesis-seam-external-v1"
_RUNNER = Path(__file__).with_name("external_runner.py")
_GITHUB = Path(__file__).resolve().parents[3]
_DEFAULTS = {
    "grid": _GITHUB / "KOMPOSOS-ENRICH",
    "sec": _GITHUB / "KOMPOSOS-SEC-master",
    "chem": _GITHUB / "KOMPOSOS-IV-CHEM",
    "silicon": _GITHUB / "KOMPOSOS-SILICON",
}
_ENV = {
    "grid": "KOMPOSOS_ENRICH_ROOT",
    "sec": "KOMPOSOS_SEC_ROOT",
    "chem": "KOMPOSOS_CHEM_ROOT",
    "silicon": "KOMPOSOS_SILICON_ROOT",
}
_LEGACY_ENV = {
    "grid": "KOMPOSOS_GRID_ROOT",
}
_GRID_REQUEST_KEYS = {
    "mode",
    "year",
    "tolerance",
    "egrid_path",
    "eia923_path",
    "discover_crosswalk",
    "sheaf",
}
_CHEM_CONTEXT_KEYS = {
    "role",
    "electrolyte",
    "voltage_context",
    "coating",
    "processing_route",
    "compatibilizer",
    "interface_type",
    "environment",
}
_CHEM_REQUEST_KEYS = {
    "mode",
    "material_a",
    "material_b",
    "domain",
    "temperature_C",
    "md_verify",
    "md_conditions",
} | _CHEM_CONTEXT_KEYS
_SILICON_REQUEST_KEYS = {
    "mode",
    "verilog_path",
    "def_path",
    "spef_path",
    "lef_path",
    "vcd_path",
    "agree_threshold",
    "gds_path",
    "layer",
    "distance",
    "design",
    "cell",
    "flatten",
    "force_flat",
    "material_a",
    "material_b",
    "context",
}


@dataclass(frozen=True)
class ExternalResult:
    domain: str
    repo: Path
    repo_checker: str
    verdicts: tuple[SeamVerdict, ...]
    truth_clashes: frozenset[tuple]
    metadata: dict


def repository_path(domain: str, override: str | Path | None = None) -> Path:
    if domain not in _DEFAULTS:
        raise ValueError(f"unsupported external domain: {domain!r}")
    configured = (
        override
        or os.environ.get(_ENV[domain])
        or os.environ.get(_LEGACY_ENV.get(domain, ""))
        or _DEFAULTS[domain]
    )
    return Path(configured).expanduser().resolve()


def normalize_request(domain: str, request: dict | None = None) -> dict:
    """Validate bridge options before starting an external interpreter."""
    value = dict(request or {})
    if domain == "sec":
        unknown = set(value) - {"mode", "target_path"}
        if unknown:
            raise ValueError(f"unknown SEC request option(s): {sorted(unknown)}")
        mode = value.get("mode", "fixture")
        if mode == "fixture":
            return {"mode": "fixture"}
        if mode != "path":
            raise ValueError(f"unsupported SEC mode: {mode!r}")
        if not value.get("target_path"):
            raise ValueError("SEC path mode requires target_path")
        target = Path(value["target_path"]).expanduser().resolve()
        if not target.exists():
            raise FileNotFoundError(f"SEC scan target does not exist: {target}")
        return {"mode": "path", "target_path": str(target)}
    if domain == "chem":
        unknown = set(value) - _CHEM_REQUEST_KEYS
        if unknown:
            raise ValueError(f"unknown CHEM request option(s): {sorted(unknown)}")
        mode = value.get("mode", "fixture")
        if mode == "fixture":
            extras = set(value) - {"mode"}
            if extras:
                raise ValueError(
                    f"CHEM fixture mode does not accept pair option(s): {sorted(extras)}"
                )
            return {"mode": "fixture"}
        if mode != "pair":
            raise ValueError(f"unsupported CHEM mode: {mode!r}")

        normalized = {"mode": "pair"}
        for option in ("material_a", "material_b"):
            item = value.get(option)
            if not isinstance(item, str) or not item.strip():
                raise ValueError(f"CHEM pair mode requires non-empty {option}")
            normalized[option] = item.strip()
        if "domain" in value:
            item = value["domain"]
            if not isinstance(item, str) or not item.strip():
                raise ValueError("CHEM domain must be a non-empty string")
            normalized["domain"] = item.strip()
        for option in _CHEM_CONTEXT_KEYS:
            if option not in value:
                continue
            item = value[option]
            if not isinstance(item, str):
                raise ValueError(f"CHEM {option} must be a string")
            if item.strip():
                normalized[option] = item.strip()
        if "temperature_C" in value:
            temperature = value["temperature_C"]
            if isinstance(temperature, bool) or not isinstance(temperature, (int, float)):
                raise ValueError("CHEM temperature_C must be numeric")
            temperature = float(temperature)
            if not math.isfinite(temperature):
                raise ValueError("CHEM temperature_C must be finite")
            normalized["temperature_C"] = temperature
        md_verify = value.get("md_verify", False)
        if not isinstance(md_verify, bool):
            raise ValueError("CHEM md_verify must be boolean")
        normalized["md_verify"] = md_verify
        if "md_conditions" in value:
            conditions = value["md_conditions"]
            if conditions is not None and not isinstance(conditions, dict):
                raise ValueError("CHEM md_conditions must be an object or null")
            normalized["md_conditions"] = conditions
        return normalized
    if domain == "silicon":
        unknown = set(value) - _SILICON_REQUEST_KEYS
        if unknown:
            raise ValueError(f"unknown SILICON request option(s): {sorted(unknown)}")
        mode = value.get("mode", "fixture")
        if mode == "fixture":
            extras = set(value) - {"mode"}
            if extras:
                raise ValueError(
                    "SILICON fixture mode does not accept input option(s): "
                    f"{sorted(extras)}"
                )
            return {"mode": "fixture"}
        if mode == "fidelity_files":
            normalized = {"mode": mode}
            for option in ("verilog_path", "def_path", "spef_path"):
                item = value.get(option)
                if not isinstance(item, str) or not item.strip():
                    raise ValueError(f"SILICON fidelity_files mode requires {option}")
                path = Path(item).expanduser().resolve()
                if not path.is_file():
                    raise FileNotFoundError(f"SILICON input does not exist: {path}")
                normalized[option] = str(path)
            for option in ("lef_path", "vcd_path"):
                item = value.get(option)
                if not item:
                    continue
                if not isinstance(item, str):
                    raise ValueError(f"SILICON {option} must be a path string")
                path = Path(item).expanduser().resolve()
                if not path.is_file():
                    raise FileNotFoundError(f"SILICON input does not exist: {path}")
                normalized[option] = str(path)
            threshold = value.get("agree_threshold", 0.75)
            if isinstance(threshold, bool) or not isinstance(threshold, (int, float)):
                raise ValueError("SILICON agree_threshold must be numeric")
            threshold = float(threshold)
            if not math.isfinite(threshold) or not 0 < threshold <= 1:
                raise ValueError("SILICON agree_threshold must be in (0, 1]")
            normalized["agree_threshold"] = threshold
            return normalized
        if mode == "dp_gds":
            item = value.get("gds_path")
            if not isinstance(item, str) or not item.strip():
                raise ValueError("SILICON dp_gds mode requires gds_path")
            path = Path(item).expanduser().resolve()
            if not path.is_file():
                raise FileNotFoundError(f"SILICON input does not exist: {path}")
            layer = value.get("layer")
            if isinstance(layer, bool) or not isinstance(layer, int) or layer < 0:
                raise ValueError("SILICON layer must be an integer >= 0")
            distance = value.get("distance")
            if isinstance(distance, bool) or not isinstance(distance, (int, float)):
                raise ValueError("SILICON distance must be numeric")
            distance = float(distance)
            if not math.isfinite(distance) or distance <= 0:
                raise ValueError("SILICON distance must be finite and > 0")
            normalized = {
                "mode": mode,
                "gds_path": str(path),
                "layer": layer,
                "distance": distance,
            }
            for option in ("design", "cell"):
                if option not in value:
                    continue
                text = value[option]
                if not isinstance(text, str) or not text.strip():
                    raise ValueError(f"SILICON {option} must be a non-empty string")
                normalized[option] = text.strip()
            for option in ("flatten", "force_flat"):
                flag = value.get(option, False)
                if not isinstance(flag, bool):
                    raise ValueError(f"SILICON {option} must be boolean")
                normalized[option] = flag
            return normalized
        if mode == "material_pair":
            normalized = {"mode": mode}
            for option in ("material_a", "material_b"):
                item = value.get(option)
                if not isinstance(item, str) or not item.strip():
                    raise ValueError(f"SILICON material_pair mode requires {option}")
                normalized[option] = item.strip()
            context = value.get("context", [])
            if not isinstance(context, list) or any(
                not isinstance(item, str) or not item.strip() for item in context
            ):
                raise ValueError("SILICON context must be a list of non-empty strings")
            normalized["context"] = [item.strip() for item in context]
            return normalized
        raise ValueError(f"unsupported SILICON mode: {mode!r}")
    if domain != "grid":
        raise ValueError(f"unsupported external domain: {domain!r}")

    unknown = set(value) - _GRID_REQUEST_KEYS
    if unknown:
        raise ValueError(f"unknown GRID request option(s): {sorted(unknown)}")
    mode = value.get("mode", "fixture")
    if mode not in {"fixture", "pipeline_fixture", "files"}:
        raise ValueError(f"unsupported GRID mode: {mode!r}")
    year = value.get("year", 2023)
    if isinstance(year, bool) or not isinstance(year, int) or year < 1900:
        raise ValueError("GRID year must be an integer >= 1900")
    tolerance = value.get("tolerance", 0.02)
    if isinstance(tolerance, bool) or not isinstance(tolerance, (int, float)):
        raise ValueError("GRID tolerance must be numeric")
    tolerance = float(tolerance)
    if not 0 < tolerance <= 1:
        raise ValueError("GRID tolerance must be in (0, 1]")
    for option in ("discover_crosswalk", "sheaf"):
        if option in value and not isinstance(value[option], bool):
            raise ValueError(f"GRID {option} must be boolean")

    normalized = {
        "mode": mode,
        "year": year,
        "tolerance": tolerance,
        "discover_crosswalk": value.get("discover_crosswalk", True),
        "sheaf": value.get("sheaf", True),
    }
    if mode == "files":
        for option in ("egrid_path", "eia923_path"):
            if not value.get(option):
                raise ValueError(f"GRID files mode requires {option}")
            path = Path(value[option]).expanduser().resolve()
            if not path.is_file():
                raise FileNotFoundError(f"GRID input does not exist: {path}")
            normalized[option] = str(path)
    return normalized


def run_external(
    domain: str,
    repo: str | Path | None = None,
    *,
    request: dict | None = None,
    timeout: float = 30.0,
) -> ExternalResult:
    """Run one repository-native check in an isolated child interpreter."""
    root = repository_path(domain, repo)
    if not root.is_dir():
        legacy = _LEGACY_ENV.get(domain)
        env_hint = _ENV[domain] + (f" or {legacy}" if legacy else "")
        raise FileNotFoundError(
            f"{domain} repository not found at {root}; set {env_hint}"
        )
    normalized = normalize_request(domain, request)
    request_json = json.dumps(normalized, sort_keys=True, allow_nan=False)
    completed = subprocess.run(
        [
            sys.executable,
            str(_RUNNER),
            domain,
            "--repo",
            str(root),
            "--request-json",
            request_json,
        ],
        cwd=root,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
        check=False,
    )
    if completed.returncode != 0:
        detail = completed.stderr.strip() or completed.stdout.strip()
        raise RuntimeError(f"{domain} external check failed: {detail}")
    try:
        payload = json.loads(completed.stdout)
    except json.JSONDecodeError as exc:
        raise RuntimeError(
            f"{domain} external check returned non-JSON output: {completed.stdout[-500:]}"
        ) from exc
    if payload.get("protocol") != PROTOCOL or payload.get("domain") != domain:
        raise RuntimeError(f"{domain} external protocol mismatch")

    verdicts = tuple(SeamVerdict.from_dict(item) for item in payload["records"])
    known_ids = set()
    for verdict in verdicts:
        if verdict.receipt_id in known_ids:
            raise RuntimeError(f"{domain} external check emitted a duplicate receipt")
        known_ids.add(verdict.receipt_id)

    reserved = {"protocol", "domain", "repo_checker", "records", "truth_clashes"}
    metadata = {key: value for key, value in payload.items() if key not in reserved}
    return ExternalResult(
        domain=domain,
        repo=root,
        repo_checker=str(payload["repo_checker"]),
        verdicts=verdicts,
        truth_clashes=frozenset(tuple(key) for key in payload.get("truth_clashes", [])),
        metadata=metadata,
    )
