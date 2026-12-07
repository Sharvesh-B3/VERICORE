"""Isolated dual-execution sandbox for the COBOL reference and Python candidate.

Each job gets ``/tmp/vericore_<job_id>/{cobol,python,artifacts}``. The COBOL
reference is compiled and run once and cached; ``/reverify`` only re-runs the
Python candidate.
"""

from __future__ import annotations

from dataclasses import dataclass, field as dc_field
from pathlib import Path


class RunnerError(RuntimeError):
    """Unexpected sandbox / toolchain failure (not a user-visible classification)."""


STATUS_OK = "OK"
STATUS_COMPILE_ERROR = "COBOL_COMPILE_ERROR"
STATUS_COBOL_RUNTIME = "COBOL_RUNTIME_ERROR"
STATUS_PYTHON_RUNTIME = "PYTHON_RUNTIME_ERROR"
STATUS_TIMEOUT = "TIMEOUT"
STATUS_OUTPUT_MISSING = "OUTPUT_MISSING"


@dataclass
class RunResult:
    stage: str  # "reference" | "candidate"
    ok: bool
    status: str
    exit_code: int | None = None
    stdout: str = ""
    stderr: str = ""
    output_path: Path | None = None
    duration_ms: int = 0
    workdir: Path | None = None
    error_line: int | None = None
    cached: bool = False

    def to_dict(self) -> dict:
        return {
            "stage": self.stage,
            "ok": self.ok,
            "status": self.status,
            "exit_code": self.exit_code,
            "stdout": self.stdout,
            "stderr": self.stderr,
            "output_path": str(self.output_path) if self.output_path else None,
            "duration_ms": self.duration_ms,
            "workdir": str(self.workdir) if self.workdir else None,
            "error_line": self.error_line,
            "cached": self.cached,
        }


def prepare_workspace(job_id: str) -> Path:
    """Create and return the per-job sandbox root."""
    raise NotImplementedError("Phase 2")


def run_reference(job_id: str, cobol_path: str | Path, dat_path: str | Path) -> RunResult:
    """Compile + run the reference COBOL program (cached per job)."""
    raise NotImplementedError("Phase 2")


def run_candidate(job_id: str, python_code: str, dat_path: str | Path) -> RunResult:
    """Write + run the generated Python candidate."""
    raise NotImplementedError("Phase 2")


def cleanup(job_id: str) -> None:
    """Remove the per-job sandbox."""
    raise NotImplementedError("Phase 2")
