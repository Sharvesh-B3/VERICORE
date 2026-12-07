"""VERICORE backend package.

Person 2 (Sharvesh) owns the deterministic verification core:

- ``layout_parser`` - COBOL DATA DIVISION -> byte offsets
- ``runner``        - isolated GnuCOBOL / Python dual execution
- ``verifier``      - zero-AI byte-offset comparator
"""

from .layout_parser import Field, Layout, LayoutError, InputInvalid, parse_cobol, validate_dat, field_at
from .runner import RunResult, prepare_workspace, run_reference, run_candidate, cleanup
from .verifier import compare
from .pipeline import verify_job

__all__ = [
    "Field",
    "Layout",
    "LayoutError",
    "InputInvalid",
    "parse_cobol",
    "validate_dat",
    "field_at",
    "RunResult",
    "prepare_workspace",
    "run_reference",
    "run_candidate",
    "cleanup",
    "compare",
    "verify_job",
]
