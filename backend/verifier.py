"""Zero-AI byte-offset comparator.

Compares the COBOL reference ``output.dat`` against the Python candidate
``output.dat`` record-by-record and byte-by-byte, mapping every differing byte
run back to a field via ``layout_parser``.
"""

from __future__ import annotations

from pathlib import Path

from .layout_parser import Layout


STATUS_OK = "OK"
STATUS_BYTE_DRIFT = "BYTE_DRIFT"
STATUS_LENGTH_SHIFT = "LENGTH_SHIFT"

KIND_VALUE_MISMATCH = "VALUE_MISMATCH"
KIND_MISSING_RECORD = "MISSING_RECORD"
KIND_EXTRA_RECORD = "EXTRA_RECORD"
KIND_LENGTH_SHIFT = "LENGTH_SHIFT"


def compare(
    reference_output: str | Path,
    candidate_output: str | Path,
    layout: Layout,
    *,
    max_diffs: int = 1000,
) -> dict:
    """Return the frozen ``verification`` block for two output files."""
    raise NotImplementedError("Phase 3")
