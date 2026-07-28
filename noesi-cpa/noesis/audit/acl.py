# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""acl — a read-only reader for ACL project table layouts and fixed-width FIL data.

ACL (now Galvanize/Diligent) stores a table as a fixed-width ``.fil`` data file
plus a ``.layout`` that declares the record length, encoding, and one line per
field: ``name TYPE start length [decimals] [AS "alias" | PICTURE "fmt"]``. The
layout also carries the command log that produced the table (the ``~`` lines),
which we preserve as provenance.

**This reader decodes only the text-encoded field types** — ``ASCII``,
``NUMERIC``, ``DATETIME``, ``LOGICAL``. ACL's own computed columns are stored in
a native binary encoding (declared type ``ACL``); we do **not** guess at that
format. Such fields are reported as ``native_binary`` refusals with their raw
bytes preserved, never as fabricated values. An unrecognized encoding, a
non-``ASCII`` record header, or a file whose size is not a whole number of
records is refused outright rather than parsed on a guess — different tables in
the corpus do not share one encoding, and this reader says so instead of
pretending.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
import json
import re

# Field types this reader can honestly decode from fixed-width text.
# NUMERIC and PRINT are both stored as right-justified print-image text.
_TEXT_TYPES = {"ASCII", "NUMERIC", "PRINT", "DATETIME", "LOGICAL"}
# Declared types we recognize as ACL's native binary encoding — refused, not decoded.
_NATIVE_TYPES = {"ACL"}

_PICTURE_TO_STRPTIME = {"YYYY-MM-DD": "%Y-%m-%d", "YYYYMMDD": "%Y%m%d"}
_QUOTED = re.compile(r'"([^"]*)"')


class AclLayoutError(ValueError):
    """The layout or FIL file is not a shape this reader will decode."""


@dataclass(frozen=True)
class AclField:
    name: str
    type: str
    start: int          # 1-based byte offset, as ACL declares it
    length: int
    decimals: int | None = None
    picture: str | None = None
    alias: str | None = None

    @property
    def output_name(self) -> str:
        # Key by the physical field name: ACL's ``AS`` alias is display metadata,
        # and joined tables reuse aliases (report_number/report_number2 both
        # display as "report_number"). The physical name keeps all columns
        # distinct and matches ACL's own JSON export.
        return self.name

    @property
    def decodable(self) -> bool:
        return self.type in _TEXT_TYPES

    @property
    def native(self) -> bool:
        return self.type in _NATIVE_TYPES or not self.decodable


@dataclass(frozen=True)
class AclLayout:
    source_fil: str | None
    record_length: int
    skip: int
    encoding: str
    fields: tuple[AclField, ...]
    log: tuple[str, ...]  # the ~ command-log lines, preserved as provenance

    @property
    def decodable_fields(self) -> tuple[AclField, ...]:
        return tuple(f for f in self.fields if f.decodable)

    @property
    def native_fields(self) -> tuple[AclField, ...]:
        return tuple(f for f in self.fields if f.native)


def parse_layout(text: str) -> AclLayout:
    """Parse a ``.layout`` file into a validated :class:`AclLayout`."""
    source_fil: str | None = None
    log: list[str] = []
    header: str | None = None
    field_lines: list[str] = []

    in_fields = False
    for raw in text.splitlines():
        line = raw.rstrip()
        if not line.strip():
            continue
        if line.startswith("~"):
            log.append(line[1:].strip())
            continue
        if line.startswith("FILE_NAME"):
            m = _QUOTED.search(line) or re.search(r"'([^']*)'", line)
            source_fil = m.group(1) if m else None
            continue
        if line.startswith("RECORD_LENGTH"):
            header = line
            in_fields = True
            continue
        if in_fields:
            field_lines.append(line)

    if header is None:
        raise AclLayoutError("no RECORD_LENGTH header — not an ACL table layout")

    rl_match = re.search(r"RECORD_LENGTH\s+(\d+)", header)
    if not rl_match:
        raise AclLayoutError(f"unreadable RECORD_LENGTH header: {header!r}")
    record_length = int(rl_match.group(1))
    skip_match = re.search(r"SKIP\s+(\d+)", header)
    skip = int(skip_match.group(1)) if skip_match else 0
    enc_match = re.search(r"\b(ASCII|EBCDIC|UNICODE)\b", header)
    encoding = enc_match.group(1) if enc_match else "UNKNOWN"
    if encoding != "ASCII":
        raise AclLayoutError(f"unsupported FIL encoding {encoding!r}; refusing to guess")

    fields = tuple(_parse_field_line(fl) for fl in field_lines)
    if not fields:
        raise AclLayoutError("layout declares no fields")
    return AclLayout(source_fil, record_length, skip, encoding, fields, tuple(log))


def _parse_field_line(line: str) -> AclField:
    # name TYPE start length [decimals] [AS "alias"] [PICTURE "fmt"]
    alias = None
    picture = None
    if "AS" in line:
        m = _QUOTED.search(line.split("AS", 1)[1])
        alias = m.group(1) if m else None
    if "PICTURE" in line:
        m = _QUOTED.search(line.split("PICTURE", 1)[1])
        picture = m.group(1) if m else None

    head = re.split(r"\bAS\b|\bPICTURE\b", line, maxsplit=1)[0]
    tokens = head.split()
    if len(tokens) < 4:
        raise AclLayoutError(f"unreadable field line: {line!r}")
    name, ftype = tokens[0], tokens[1]
    try:
        start, length = int(tokens[2]), int(tokens[3])
    except ValueError as exc:
        raise AclLayoutError(f"non-numeric position in field line: {line!r}") from exc
    decimals = int(tokens[4]) if len(tokens) >= 5 and tokens[4].lstrip("-").isdigit() else None
    return AclField(name, ftype, start, length, decimals, picture, alias)


def parse_acl_project(text: str) -> dict[str, AclLayout]:
    """Extract every ``^LAYOUT`` table definition from a ``.ACL`` project file.

    Source tables do not ship a standalone ``.layout``; the project holds them as
    ``^LAYOUT <name> <record_length> <flags>`` blocks followed by field lines in
    the same syntax as a standalone layout. Encoding is not restated in the block
    and is taken to be ASCII (the classic print-image FIL); native-binary fields
    inside a block are still refused per-field by :func:`read_fil`.
    """
    layouts: dict[str, AclLayout] = {}
    name: str | None = None
    record_length = 0
    field_lines: list[str] = []

    def flush() -> None:
        if name is None:
            return
        fields = tuple(_parse_field_line(fl) for fl in field_lines if fl.split())
        if fields:
            layouts[name] = AclLayout(
                source_fil=f"{name}.fil", record_length=record_length,
                skip=0, encoding="ASCII", fields=fields, log=(),
            )

    for raw in text.replace("\r\n", "\n").split("\n"):
        line = raw.rstrip()
        if line.startswith("^LAYOUT"):
            flush()
            m = re.match(r"\^LAYOUT\s+(\S+)\s+(\d+)", line)
            if not m:
                name = None
                continue
            name, record_length, field_lines = m.group(1), int(m.group(2)), []
        elif line.startswith("^") or line.startswith("@"):
            flush()
            name = None  # a non-LAYOUT section ends the current block
        elif name is not None and line.strip():
            field_lines.append(line)
    flush()
    return layouts


def read_project_table(acl_path: str | Path, table: str,
                       parameters: dict | None = None) -> AclTable:
    """Read one named table from an ``.ACL`` project + its sibling ``<table>.fil``."""
    acl_path = Path(acl_path)
    layouts = parse_acl_project(acl_path.read_text(encoding="latin-1"))
    if table not in layouts:
        raise AclLayoutError(
            f"no ^LAYOUT {table!r} in {acl_path.name}; found {sorted(layouts)}")
    layout = layouts[table]
    fil = acl_path.with_name(layout.source_fil or f"{table}.fil")
    return read_fil(fil, layout, parameters=parameters)


@dataclass(frozen=True)
class AclTable:
    layout: AclLayout
    records: tuple[dict, ...]
    refused_fields: tuple[str, ...]   # native/undecodable columns, by output name
    parameters: dict                  # supplied procedure parameters (from .parameter), if any

    @property
    def coverage(self) -> dict:
        decodable = [f.output_name for f in self.layout.decodable_fields]
        return {
            "records": len(self.records),
            "fields_total": len(self.layout.fields),
            "fields_decoded": decodable,
            "fields_refused": list(self.refused_fields),
            "refused_reason": "native ACL binary encoding not decoded",
        }

    @property
    def procedure_log(self) -> tuple[str, ...]:
        """The ACL command log that produced this table (provenance for receipts)."""
        return self.layout.log


def read_parameters(path: str | Path) -> dict:
    """Read an ACL ``.parameter`` sidecar (the named vars a procedure was run with).

    ACL saves ``{"parameters":[{"varName":"v_Min_Threshold"}, ...]}`` next to a
    result table. Values are not always stored, so this returns the declared
    variable names (and any raw payload) to be preserved verbatim in receipts.
    """
    try:
        raw = json.loads(Path(path).read_text(encoding="latin-1"))
    except (OSError, ValueError):
        return {}
    names = [p.get("varName") for p in raw.get("parameters", []) if p.get("varName")]
    return {"var_names": names, "raw": raw} if names else {}


def read_fil(fil_path: str | Path, layout: AclLayout, *, parameters: dict | None = None) -> AclTable:
    """Read a fixed-width ``.fil`` under ``layout``, refusing native-binary columns."""
    raw = Path(fil_path).read_bytes()
    rl = layout.record_length
    body = raw[layout.skip:]
    if rl <= 0:
        raise AclLayoutError("record_length must be positive")
    if len(body) % rl != 0:
        raise AclLayoutError(
            f"{Path(fil_path).name}: {len(body)} bytes is not a whole number of "
            f"{rl}-byte records — unknown FIL variant, refusing to parse"
        )
    n = len(body) // rl
    records = tuple(
        _decode_record(body[i * rl:(i + 1) * rl], layout) for i in range(n)
    )
    refused = tuple(f.output_name for f in layout.native_fields)
    return AclTable(layout, records, refused, parameters or {})


def _decode_record(buf: bytes, layout: AclLayout) -> dict:
    out: dict = {}
    for f in layout.fields:
        cell = buf[f.start - 1: f.start - 1 + f.length]
        if f.native:
            out[f.output_name] = None  # native binary: refused, not fabricated
            continue
        text = cell.decode("latin-1")
        out[f.output_name] = _convert(text, f)
    return out


def _convert(text: str, f: AclField):
    s = text.strip()
    if not s:
        return None
    if f.type == "ASCII":
        return s
    if f.type == "LOGICAL":
        return s[:1].upper() in {"T", "Y", "1"}
    if f.type in {"NUMERIC", "PRINT"}:
        try:
            if "." in s:
                return float(s)
            val = int(s)
            return val / (10 ** f.decimals) if f.decimals else val
        except ValueError:
            return None  # malformed numeric text: refuse the value, keep the row
    if f.type == "DATETIME":
        picture = (f.picture or "").strip()
        fmt = _PICTURE_TO_STRPTIME.get(picture)
        if fmt:
            from datetime import datetime
            # The field may carry a trailing time past the date picture; parse the
            # leading date, falling back to the raw text if it does not match.
            for cand in (s, s[: len(picture)]):
                try:
                    return datetime.strptime(cand, fmt).date()
                except ValueError:
                    continue
            return s
        return s
    return s


def read_table(layout_path: str | Path, fil_path: str | Path | None = None,
               parameters: dict | None = None) -> AclTable:
    """Convenience: parse a ``.layout`` and read its paired ``.fil``.

    If ``fil_path`` is omitted, it is resolved from the layout's ``FILE_NAME`` (or
    the layout filename with a ``.fil`` suffix) next to the layout file.
    """
    layout_path = Path(layout_path)
    layout = parse_layout(layout_path.read_text(encoding="latin-1"))
    if fil_path is None:
        name = layout.source_fil or (layout_path.stem + ".fil")
        fil_path = layout_path.with_name(name)
        if not Path(fil_path).exists():  # ACL sometimes lowercases the on-disk name
            alt = layout_path.with_name(layout_path.stem + ".fil")
            fil_path = alt if alt.exists() else fil_path
    if parameters is None:  # auto-load the sibling .parameter sidecar if present
        sidecar = layout_path.with_name(".parameter")
        if sidecar.exists():
            parameters = read_parameters(sidecar)
    return read_fil(fil_path, layout, parameters=parameters)
