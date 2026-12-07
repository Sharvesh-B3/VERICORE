"""COBOL ``DATA DIVISION`` layout extractor.

Deterministically parses ``01`` / ``05`` ... level records and expands ``PIC``
clauses into exact byte offsets. No network, no AI, no third-party deps.

Offset contract (frozen in ``CONTRACT.md``):
    start_byte  1-based inclusive
    byte_length field width
    end_byte    start_byte + byte_length - 1

Supported subset
----------------
* fixed-format (columns 1-6 sequence, 7 indicator, 8-72 code) and free format
* ``PIC`` symbols: ``9 X A V S P Z *`` and editing characters
* ``USAGE``: DISPLAY, COMP/COMP-4/COMP-5/BINARY, COMP-3/PACKED-DECIMAL
* ``OCCURS n TIMES`` (width multiplied), ``REDEFINES`` (overlaid, not resized)
* ``OCCURS ... DEPENDING ON`` and unknown usages are flagged, never guessed
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field as dc_field
from pathlib import Path
from typing import Iterator


class LayoutError(ValueError):
    """Base error for layout parsing / validation failures."""


class InputInvalid(LayoutError):
    """The supplied ``.dat`` does not match the parsed record layout."""


# --------------------------------------------------------------------------- #
# Data model
# --------------------------------------------------------------------------- #


@dataclass
class Field:
    level: int
    name: str
    path: str
    pic: str | None
    usage: str
    start_byte: int
    byte_length: int
    decimal_places: int = 0
    sign: bool = False
    is_group: bool = False
    flags: list[str] = dc_field(default_factory=list)
    children: list["Field"] = dc_field(default_factory=list)

    # Internal bookkeeping (not part of the frozen JSON contract).
    occurs: int = 1
    redefines: str | None = None

    @property
    def end_byte(self) -> int:
        return self.start_byte + self.byte_length - 1

    def walk(self) -> Iterator["Field"]:
        yield self
        for child in self.children:
            yield from child.walk()

    def to_dict(self, *, with_children: bool = True) -> dict:
        data = {
            "level": self.level,
            "name": self.name,
            "path": self.path,
            "pic": self.pic,
            "usage": self.usage,
            "start_byte": self.start_byte,
            "byte_length": self.byte_length,
            "end_byte": self.end_byte,
            "decimal_places": self.decimal_places,
            "sign": self.sign,
            "is_group": self.is_group,
            "flags": list(self.flags),
        }
        if with_children:
            data["children"] = [c.to_dict() for c in self.children]
        return data


@dataclass
class Layout:
    source_file: str
    record_name: str
    record_width: int
    tree: Field
    flat: list[Field] = dc_field(default_factory=list)
    warnings: list[str] = dc_field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "record_name": self.record_name,
            "record_width": self.record_width,
            "source_file": self.source_file,
            "warnings": list(self.warnings),
            "fields": [f.to_dict(with_children=False) for f in self.flat],
            "tree": self.tree.to_dict(),
        }

    def leaves(self) -> list[Field]:
        return [f for f in self.flat if not f.is_group]


# --------------------------------------------------------------------------- #
# Source normalisation
# --------------------------------------------------------------------------- #

_LEVEL_RE = re.compile(r"^\s*(\d{1,2})\s+([A-Za-z0-9][A-Za-z0-9_-]*)\b(.*)$", re.S)
_PIC_RE = re.compile(r"\bPIC(?:TURE)?\s+(?:IS\s+)?(\S+)", re.I)
_USAGE_RE = re.compile(
    r"\b(COMPUTATIONAL-3|COMP-3|PACKED-DECIMAL|COMPUTATIONAL-4|COMP-4|"
    r"COMPUTATIONAL-5|COMP-5|COMPUTATIONAL|COMP|BINARY|DISPLAY)\b",
    re.I,
)
_OCCURS_RE = re.compile(r"\bOCCURS\s+(\d+)(?:\s+TO\s+(\d+))?\s*(?:TIMES)?", re.I)
_REDEFINES_RE = re.compile(r"\bREDEFINES\s+([A-Za-z0-9-]+)", re.I)
_SIGN_SEPARATE_RE = re.compile(
    r"\bSIGN\s+(?:IS\s+)?(?:LEADING|TRAILING)?\s*SEPARATE\b", re.I
)
_SELECT_RE = re.compile(
    r"\bSELECT\s+([A-Za-z0-9-]+)\s+ASSIGN\s+TO\s+(?:\"([^\"]*)\"|(\S+))", re.I
)

_PACKED_USAGES = {"COMP-3", "COMPUTATIONAL-3", "PACKED-DECIMAL"}
_BINARY_USAGES = {
    "COMP",
    "COMPUTATIONAL",
    "COMP-4",
    "COMPUTATIONAL-4",
    "COMP-5",
    "COMPUTATIONAL-5",
    "BINARY",
}


def _code_of(line: str) -> tuple[bool, str] | None:
    """Return ``(is_continuation, code)`` for one physical line, or ``None``.

    Handles fixed-format indicators (comment, continuation) and free-format
    ``*>`` comments. Fixed-format code is truncated at column 72.
    """
    if not line.strip():
        return None
    # fixed-format comment: '*' or '/' in the indicator column
    if len(line) > 6 and line[6] in "*/":
        return None
    # free-format comment
    if line.lstrip().startswith("*>"):
        return None
    # inline comment
    idx = line.find("*>")
    if idx != -1:
        line = line[:idx]

    seq = line[:6]
    if (
        len(line) >= 7
        and all(c.isdigit() or c == " " for c in seq)
        and line[6] in " -"
    ):
        indicator = line[6]
        code = line[7:72]
        if not code.strip():
            return None
        return (indicator == "-", code)

    if not line.strip():
        return None
    return (False, line)


def _logical_text(path: Path) -> str:
    buf = ""
    for line in path.read_text(encoding="latin-1").splitlines():
        resolved = _code_of(line)
        if resolved is None:
            continue
        is_continuation, code = resolved
        buf += code if is_continuation else " " + code
    return buf


def _split_entries(text: str) -> list[str]:
    """Split COBOL text into period-terminated data entries.

    Periods inside quoted literals and decimal points (``PIC 9.99``) are not
    treated as terminators.
    """
    entries: list[str] = []
    buf: list[str] = []
    in_quote = False
    for i, c in enumerate(text):
        if c == '"':
            in_quote = not in_quote
            buf.append(c)
        elif c == "." and not in_quote:
            nxt = text[i + 1] if i + 1 < len(text) else ""
            # A separator period is followed by whitespace or end of text.
            # Anything else (e.g. PIC Z(3).99) is a literal decimal point.
            if nxt and not nxt.isspace():
                buf.append(c)
            else:
                entry = re.sub(r"\s+", " ", "".join(buf)).strip()
                if entry:
                    entries.append(entry)
                buf = []
        else:
            buf.append(c)
    tail = re.sub(r"\s+", " ", "".join(buf)).strip()
    if tail:
        entries.append(tail)
    return entries


# --------------------------------------------------------------------------- #
# PIC expansion
# --------------------------------------------------------------------------- #


def _expand_pic(pic: str) -> tuple[list[str], bool]:
    """Expand a PIC string into one token per symbol position."""
    u = pic.strip().upper().replace(" ", "")
    signed = u.startswith("S")
    if signed:
        u = u[1:]

    tokens: list[str] = []
    i = 0
    while i < len(u):
        c = u[i]
        if c in "9XA":
            repeat = 1
            if i + 1 < len(u) and u[i + 1] == "(":
                close = u.find(")", i + 2)
                if close == -1:
                    break
                repeat = int(u[i + 2 : close])
                i = close + 1
            else:
                i += 1
            tokens.extend([c] * repeat)
        elif c in "VP":
            tokens.append(c)
            i += 1
        elif c in "Z*":
            repeat = 1
            if i + 1 < len(u) and u[i + 1] == "(":
                close = u.find(")", i + 2)
                if close == -1:
                    break
                repeat = int(u[i + 2 : close])
                i = close + 1
            else:
                i += 1
            tokens.extend(["E"] * repeat)
        elif c in ".,+-/$B0":
            tokens.append("E")
            i += 1
        elif c.isdigit():
            tokens.append("9")
            i += 1
        else:
            i += 1
    return tokens, signed


def _pic_size(
    pic: str, usage: str, sign_separate: bool
) -> tuple[int, int, bool, list[str]]:
    """Return ``(byte_length, decimal_places, signed, flags)`` for a PIC."""
    tokens, signed = _expand_pic(pic)
    flags: list[str] = []

    numeric_positions = sum(1 for t in tokens if t in "9E")
    is_alphanumeric = any(t in "XA" for t in tokens)

    decimals = 0
    if "V" in tokens:
        v_index = tokens.index("V")
        decimals = sum(1 for t in tokens[v_index + 1 :] if t in "9E")

    if "P" in tokens:
        flags.append("SCALING")

    usage_upper = usage.upper()
    if usage_upper in _PACKED_USAGES:
        # digits + one sign nibble, rounded up to whole bytes
        byte_length = math.ceil((numeric_positions + 1) / 2)
    elif usage_upper in _BINARY_USAGES:
        if numeric_positions <= 4:
            byte_length = 2
        elif numeric_positions <= 9:
            byte_length = 4
        elif numeric_positions <= 18:
            byte_length = 8
        else:
            byte_length = 8
            flags.append("UNSUPPORTED_USAGE")
    else:
        # DISPLAY: every position except V / P / S occupies a byte
        byte_length = sum(1 for t in tokens if t not in ("V", "P", "S"))
        if signed and sign_separate:
            byte_length += 1

    if any(t == "E" for t in tokens):
        flags.append("EDITED")
    if is_alphanumeric:
        decimals = 0
        signed = False
    if sign_separate:
        flags.append("SIGN_SEPARATE")

    return byte_length, decimals, signed, flags


# --------------------------------------------------------------------------- #
# Clause parsing
# --------------------------------------------------------------------------- #


@dataclass
class _Clauses:
    pic: str | None = None
    usage: str = "DISPLAY"
    occurs: int = 1
    redefines: str | None = None
    width: int = 0
    decimals: int = 0
    sign: bool = False
    flags: list[str] = dc_field(default_factory=list)


def _parse_clauses(rest: str) -> _Clauses:
    out = _Clauses()

    pic_match = _PIC_RE.search(rest)
    if pic_match:
        out.pic = pic_match.group(1).upper()

    # Ignore quoted literals when sniffing clauses (VALUE "COMP-3", etc.)
    rest_plain = re.sub(r'"[^"]*"', '""', rest)

    usage_match = _USAGE_RE.search(rest_plain)
    if usage_match:
        out.usage = usage_match.group(1).upper()

    sign_separate = bool(_SIGN_SEPARATE_RE.search(rest_plain))

    redefines_match = _REDEFINES_RE.search(rest_plain)
    if redefines_match:
        out.redefines = redefines_match.group(1).upper()
        out.flags.append("REDEFINES")

    occurs_match = _OCCURS_RE.search(rest_plain)
    if occurs_match:
        out.occurs = int(occurs_match.group(2) or occurs_match.group(1))
        out.flags.append("OCCURS")
        if re.search(r"\bDEPENDING\s+(?:ON\s+)?[A-Za-z0-9-]+", rest_plain, re.I):
            out.flags.append("OCCURS_DEPENDING_ON")

    if out.pic:
        width, decimals, sign, pic_flags = _pic_size(out.pic, out.usage, sign_separate)
        out.width = width
        out.decimals = decimals
        out.sign = sign
        out.flags.extend(pic_flags)
    elif out.usage.upper() not in {"DISPLAY"}:
        out.flags.append("UNSUPPORTED_USAGE")

    return out


# --------------------------------------------------------------------------- #
# Record selection
# --------------------------------------------------------------------------- #


def _select_entry(entries: list[str], preference: str = "input") -> str | None:
    fallback: str | None = None
    for entry in entries:
        match = _SELECT_RE.search(entry)
        if not match:
            continue
        name = match.group(1).upper()
        target = (match.group(2) or match.group(3) or "").lower()
        if preference and preference.lower() in target:
            return name
        if fallback is None:
            fallback = name
    return fallback


def _record_start(entries: list[str], select_name: str | None) -> int | None:
    if select_name:
        for i, entry in enumerate(entries):
            if re.match(rf"^FD\s+{re.escape(select_name)}\b", entry, re.I):
                for j in range(i + 1, len(entries)):
                    match = _LEVEL_RE.match(entries[j])
                    if match and int(match.group(1)) in (1, 77):
                        return j
                return None

    # Fallback: first 01 after FILE SECTION, else first 01 anywhere.
    file_section = None
    for i, entry in enumerate(entries):
        if re.search(r"\bFILE\s+SECTION\b", entry, re.I):
            file_section = i
            break
    start = file_section if file_section is not None else 0
    for i in range(start, len(entries)):
        match = _LEVEL_RE.match(entries[i])
        if match and int(match.group(1)) in (1, 77):
            return i
    return None


def _collect_record(entries: list[str], start: int) -> list[str]:
    selected = [entries[start]]
    for entry in entries[start + 1 :]:
        match = _LEVEL_RE.match(entry)
        if not match:
            if re.match(r"^(FD|SD)\s", entry, re.I):
                break
            continue
        level = int(match.group(1))
        if level in (1, 66, 77):
            break
        if level == 88 or level > 49:
            continue  # condition names / constants add no storage
        selected.append(entry)
    return selected


# --------------------------------------------------------------------------- #
# Offset assignment
# --------------------------------------------------------------------------- #


def _assign(
    node: Field,
    cursor: int,
    siblings: dict[str, Field],
    parent_path: str,
    warnings: list[str],
) -> int:
    node.path = f"{parent_path}.{node.name}" if parent_path else node.name

    target = siblings.get(node.redefines) if node.redefines else None

    if node.children:
        node.is_group = True
        base = target.start_byte if target is not None else cursor
        node.start_byte = base
        local: dict[str, Field] = {}
        c = base
        for child in node.children:
            c = _assign(child, c, local, node.path, warnings)
            local[child.name] = child
        width = c - base
        if node.occurs > 1:
            width *= node.occurs
            c = base + width
        node.byte_length = width
        if target is not None:
            return cursor  # overlay: do not advance the cursor
        return c

    if target is not None:
        node.start_byte = target.start_byte
        return cursor

    node.start_byte = cursor
    node.byte_length *= max(node.occurs, 1)
    if node.byte_length == 0:
        warnings.append(f"zero-width field: {node.path}")
    return cursor + node.byte_length


# --------------------------------------------------------------------------- #
# Public API
# --------------------------------------------------------------------------- #


def parse_cobol(path: str | Path, *, assign_contains: str = "input") -> Layout:
    """Parse a record layout out of a COBOL source file.

    ``assign_contains`` chooses which ``SELECT ... ASSIGN TO`` file to follow.
    Use ``"input"`` for the record read from the ``.dat``, ``"output"`` for the
    record written to ``output.dat`` (falls back to the same record if the
    program has only one ``SELECT``).
    """
    path = Path(path)
    if not path.exists():
        raise LayoutError(f"source not found: {path}")

    entries = _split_entries(_logical_text(path))
    if not entries:
        raise LayoutError(f"no COBOL data entries found in {path}")

    select_name = _select_entry(entries, assign_contains)
    start = _record_start(entries, select_name)
    if start is None:
        raise LayoutError(f"no 01/77 record found in {path}")

    selected = _collect_record(entries, start)
    warnings: list[str] = []

    root: Field | None = None
    stack: list[Field] = []
    for entry in selected:
        match = _LEVEL_RE.match(entry)
        if not match:
            continue
        level = int(match.group(1))
        name = match.group(2).upper()
        clauses = _parse_clauses(match.group(3))

        node = Field(
            level=level,
            name=name,
            path=name,
            pic=clauses.pic,
            usage=clauses.usage,
            start_byte=0,
            byte_length=clauses.width,
            decimal_places=clauses.decimals,
            sign=clauses.sign,
            flags=list(clauses.flags),
            occurs=clauses.occurs,
            redefines=clauses.redefines,
        )

        if root is None:
            root = node
            stack = [node]
        else:
            while stack and stack[-1].level >= level:
                stack.pop()
            if not stack:
                break
            stack[-1].children.append(node)
            stack.append(node)

    if root is None:
        raise LayoutError(f"could not build record tree for {path}")

    _assign(root, 1, {}, "", warnings)

    if root.byte_length <= 0:
        raise LayoutError(f"record '{root.name}' has zero width in {path}")

    if any("REDEFINES" in f.flags for f in root.walk()):
        warnings.append("REDEFINES overlaid; overlaying fields share byte ranges")
    if any("OCCURS_DEPENDING_ON" in f.flags for f in root.walk()):
        warnings.append("OCCURS ... DEPENDING ON sized at maximum occurrence")

    flat = list(root.walk())
    return Layout(
        source_file=path.name,
        record_name=root.name,
        record_width=root.byte_length,
        tree=root,
        flat=flat,
        warnings=warnings,
    )


def validate_dat(layout: Layout, dat_path: str | Path) -> int:
    """Validate a ``.dat`` file against ``layout``; return the record count."""
    dat_path = Path(dat_path)
    if not dat_path.exists():
        raise InputInvalid(f"data file not found: {dat_path}")

    width = layout.record_width
    data = dat_path.read_bytes()

    if b"\n" in data:
        lines = data.split(b"\n")
        if lines and lines[-1] == b"":
            lines.pop()
        for index, line in enumerate(lines, start=1):
            line = line.rstrip(b"\r")
            if len(line) > width:
                raise InputInvalid(
                    f"record {index} is {len(line)} bytes, wider than the "
                    f"parsed record width of {width}"
                )
        return len(lines)

    if width <= 0:
        raise InputInvalid("parsed record width is zero")
    if len(data) == 0:
        return 0
    if len(data) % width != 0:
        if len(data) < width:
            return 1  # a single record with trailing spaces trimmed
        raise InputInvalid(
            f"data size {len(data)} is not a multiple of record width {width}"
        )
    return len(data) // width


def field_at(layout: Layout, byte_offset: int) -> Field | None:
    """Return the leaf field covering ``byte_offset`` (1-based inclusive)."""
    matches = [
        f
        for f in layout.flat
        if not f.is_group
        and f.byte_length > 0
        and f.start_byte <= byte_offset <= f.end_byte
    ]
    if not matches:
        return None
    # Prefer the narrowest field; on overlays prefer the latest declaration.
    order = {id(f): i for i, f in enumerate(layout.flat)}
    return min(matches, key=lambda f: (f.byte_length, -order[id(f)]))
