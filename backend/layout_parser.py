"""COBOL ``DATA DIVISION`` layout extractor.

Deterministically parses ``01`` / ``05`` ... level records and expands ``PIC``
clauses into exact byte offsets. No network, no AI, no third-party deps.

Offset contract (frozen in ``CONTRACT.md``):
    start_byte  1-based inclusive
    byte_length field width
    end_byte    start_byte + byte_length - 1
"""

from __future__ import annotations

from dataclasses import dataclass, field as dc_field
from pathlib import Path
from typing import Iterator


class LayoutError(ValueError):
    """Base error for layout parsing / validation failures."""


class InputInvalid(LayoutError):
    """The supplied ``.dat`` does not match the parsed record layout."""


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


def parse_cobol(path: str | Path) -> Layout:
    """Parse the input record layout out of a COBOL source file."""
    raise NotImplementedError("Phase 1")


def validate_dat(layout: Layout, dat_path: str | Path) -> int:
    """Validate a ``.dat`` file against ``layout``; return the record count."""
    raise NotImplementedError("Phase 1")


def field_at(layout: Layout, byte_offset: int) -> Field | None:
    """Return the leaf field covering ``byte_offset`` (1-based inclusive)."""
    raise NotImplementedError("Phase 1")
