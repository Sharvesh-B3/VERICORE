"""Integration seam: layout -> dual execution -> byte verification.

This is the thin orchestrator Aditya's ``POST /api/modernize`` and
``POST /api/jobs/{id}/reverify`` call. It contains no Gemini logic and no HTTP;
it only wires the three deterministic modules together and returns the frozen
JSON blocks plus the failure taxonomy from ``CONTRACT.md``.
"""

from __future__ import annotations

from pathlib import Path

from . import runner, verifier
from .layout_parser import Layout, LayoutError, InputInvalid, parse_cobol, validate_dat

INPUT_INVALID = "INPUT_INVALID"
OK = "OK"

LAYOUT_SOURCE_OUTPUT = "output"
LAYOUT_SOURCE_INPUT_FALLBACK = "input_fallback"


def _select_diff_layout(input_layout: Layout, output_layout: Layout) -> tuple[Layout, str]:
    """Choose the layout used to map output bytes back to COBOL fields.

    CardDemo-style programs declare the output FD as a single ``PIC X(n)`` and
    ``MOVE`` the input record into it. That output record has one leaf covering
    the whole width, so diffs would lose their field names. When input and
    output widths match, map through the input layout instead.
    """
    if (
        output_layout.record_width == input_layout.record_width
        and len(output_layout.leaves()) == 1
        and len(input_layout.leaves()) > 1
    ):
        return input_layout, LAYOUT_SOURCE_INPUT_FALLBACK
    return output_layout, LAYOUT_SOURCE_OUTPUT


def _error(kind: str, stage: str, message: str, detail: str = "", line: int | None = None) -> dict:
    return {
        "kind": kind,
        "stage": stage,
        "message": message,
        "detail": detail,
        "line": line,
    }


def verify_job(
    job_id: str,
    cobol_path: str | Path,
    dat_path: str | Path,
    python_code: str,
    *,
    max_diffs: int = 1000,
    run_timeout_s: float = runner.DEFAULT_RUN_TIMEOUT_S,
    artifacts_dir: str | Path | None = None,
) -> dict:
    """Run the full VERICORE verification pipeline for one job.

    Returns ``{status, layout, input_layout, layout_source, verification,
    reference, candidate, errors}``. ``status`` follows the shared failure
    taxonomy; ``BYTE_DRIFT`` is a valid completed job, not an error.
    """
    result: dict = {
        "job_id": job_id,
        "status": OK,
        "layout": None,
        "input_layout": None,
        "layout_source": None,
        "verification": None,
        "reference": None,
        "candidate": None,
        "errors": [],
    }

    # 1. Layout + input validation
    try:
        input_layout = parse_cobol(cobol_path, assign_contains="input")
        try:
            output_layout = parse_cobol(cobol_path, assign_contains="output")
        except LayoutError:
            output_layout = input_layout
        diff_layout, layout_source = _select_diff_layout(input_layout, output_layout)
        result["layout"] = diff_layout.to_dict()
        result["input_layout"] = input_layout.to_dict()
        result["layout_source"] = layout_source
        validate_dat(input_layout, dat_path)
    except InputInvalid as exc:
        result["status"] = INPUT_INVALID
        result["errors"].append(_error(INPUT_INVALID, "layout", str(exc)))
        return result
    except LayoutError as exc:
        result["status"] = INPUT_INVALID
        result["errors"].append(_error(INPUT_INVALID, "layout", str(exc)))
        return result

    # 2. Reference COBOL (cached per job)
    reference = runner.run_reference(
        job_id, cobol_path, dat_path, timeout_s=run_timeout_s
    )
    result["reference"] = reference.to_dict()
    if not reference.ok:
        result["status"] = reference.status
        result["errors"].append(
            _error(reference.status, "reference", "reference COBOL run failed",
                   reference.stderr, reference.error_line)
        )
        return result

    # 3. Python candidate
    candidate = runner.run_candidate(
        job_id, python_code, dat_path, timeout_s=run_timeout_s
    )
    result["candidate"] = candidate.to_dict()
    if not candidate.ok:
        result["status"] = candidate.status
        result["errors"].append(
            _error(candidate.status, "candidate", "Python candidate failed",
                   candidate.stderr, candidate.error_line)
        )
        return result

    # 4. Byte comparison
    verification = verifier.compare(
        reference.output_path,
        candidate.output_path,
        diff_layout,
        max_diffs=max_diffs,
        artifacts_dir=artifacts_dir,
    )
    result["verification"] = verification
    result["status"] = verification["status"]
    return result
