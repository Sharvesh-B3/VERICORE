"""Isolated dual-execution sandbox for the COBOL reference and Python candidate.

Each job gets ``/tmp/vericore_<job_id>/{cobol,python,artifacts}``. The COBOL
reference is compiled and run once and cached; ``/reverify`` only re-runs the
Python candidate.

Isolation is process-level: separate working directories, timeouts, and POSIX
rlimits. This is *not* a container and does not create a network namespace.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path


class RunnerError(RuntimeError):
    """Unexpected sandbox / toolchain failure (not a user-visible classification)."""


STATUS_OK = "OK"
STATUS_COMPILE_ERROR = "COBOL_COMPILE_ERROR"
STATUS_COBOL_RUNTIME = "COBOL_RUNTIME_ERROR"
STATUS_PYTHON_RUNTIME = "PYTHON_RUNTIME_ERROR"
STATUS_TIMEOUT = "TIMEOUT"
STATUS_OUTPUT_MISSING = "OUTPUT_MISSING"

DEFAULT_RUN_TIMEOUT_S = 5.0
DEFAULT_COMPILE_TIMEOUT_S = 30.0
_MAX_CAPTURE = 16_384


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


# --------------------------------------------------------------------------- #
# Toolchain discovery
# --------------------------------------------------------------------------- #


def _cobc_binary(prefix: Path) -> Path | None:
    for rel in ("usr/bin/cobc", "bin/cobc.exe", "bin/cobc"):
        candidate = prefix / rel
        if candidate.is_file():
            return candidate
    return None


def _local_prefix() -> Path | None:
    """Locate a self-contained GnuCOBOL prefix.

    Checks ``VERICORE_GNucOBOL_PREFIX`` first, then the no-root Linux install,
    then the common MSYS2/UCRT64 locations used on Windows.
    """
    explicit = os.environ.get("VERICORE_GNucOBOL_PREFIX")
    if explicit:
        prefix = Path(explicit)
        return prefix if _cobc_binary(prefix) is not None else None

    candidates = [Path.home() / ".local" / "gnucobol"]
    if os.name == "nt":
        candidates += [Path(r"C:\msys64\ucrt64"), Path(r"C:\msys64\mingw64")]
    for prefix in candidates:
        if _cobc_binary(prefix) is not None:
            return prefix
    return None


def _cobc_invocation() -> tuple[str, list[str], dict[str, str]]:
    """Return ``(cobc_path, extra_args, extra_env)``.

    ``extra_env`` always carries the GnuCOBOL runtime directories so the
    compiled program can find its config/copybooks on every platform, including
    Windows/MSYS2 and the no-root Linux install.
    """
    override = os.environ.get("VERICORE_COBC")
    prefix = _local_prefix()

    if override:
        cobc = override
    elif prefix is not None:
        cobc = str(_cobc_binary(prefix))
    else:
        cobc = shutil.which("cobc") or "cobc"

    if not Path(cobc).exists() and shutil.which(cobc) is None:
        raise RunnerError(
            "GnuCOBOL 'cobc' not found. Run scripts/setup_gnucobol_local.sh "
            "or install gnucobol, then set VERICORE_COBC if it is non-standard."
        )

    resolved = Path(cobc) if Path(cobc).exists() else Path(shutil.which(cobc))
    # cobc lives in <root>/bin, so <root> holds include/, lib/ and share/.
    root = resolved.parent.parent
    extra_args: list[str] = []
    extra_env: dict[str, str] = {}

    # Skip the standard /usr prefix: the system toolchain already finds these.
    if root not in (Path("/"), Path("/usr"), Path("/usr/local")):
        for include in (root / "include", root / "include" / "x86_64-linux-gnu"):
            if include.is_dir():
                extra_args.append(f"-I{include}")
        lib = root / "lib" / "x86_64-linux-gnu"
        if not lib.is_dir():
            lib = root / "lib"
        if lib.is_dir():
            extra_args.append(f"-L{lib}")
            if os.name != "nt":
                extra_env["LD_LIBRARY_PATH"] = str(lib)

    share = root / "share" / "gnucobol"
    config = (
        os.environ.get("VERICORE_COB_CONFIG_DIR")
        or os.environ.get("COB_CONFIG_DIR")
    )
    copy_dir = (
        os.environ.get("VERICORE_COB_COPY_DIR")
        or os.environ.get("COB_COPY_DIR")
    )
    if not config and (share / "config").is_dir():
        config = str(share / "config")
    if not copy_dir and (share / "copy").is_dir():
        copy_dir = str(share / "copy")

    if os.name == "nt":
        # cobc may come from PATH (MSYS2 shell); use the UCRT64 runtime dirs.
        ucrt = Path(r"C:\msys64\ucrt64\share\gnucobol")
        if not config and (ucrt / "config").is_dir():
            config = str(ucrt / "config")
        if not copy_dir and (ucrt / "copy").is_dir():
            copy_dir = str(ucrt / "copy")

    if config:
        extra_env["COB_CONFIG_DIR"] = config
    if copy_dir:
        extra_env["COB_COPY_DIR"] = copy_dir
    return cobc, extra_args, extra_env


_ENV_PASSTHROUGH = {
    "PATH",
    "HOME",
    "USERPROFILE",
    "SYSTEMROOT",
    "SYSTEMDRIVE",
    "WINDIR",
    "COMSPEC",
    "PATHEXT",
    "TEMP",
    "TMP",
    "TMPDIR",
    "LANG",
    "LC_ALL",
}


def _sandbox_env(ws: Path, extra: dict[str, str] | None = None) -> dict[str, str]:
    env = {key: value for key, value in os.environ.items() if key in _ENV_PASSTHROUGH}
    env.setdefault("PATH", "/usr/local/bin:/usr/bin:/bin")
    env.setdefault("HOME", os.environ.get("USERPROFILE", "/tmp"))
    env["LANG"] = "C.UTF-8"
    env["LC_ALL"] = "C.UTF-8"
    # Fixed-length LINE SEQUENTIAL records (GnuCOBOL 3.2+) keep trailing spaces,
    # so reference and candidate outputs can be compared byte-for-byte.
    env["COB_LS_FIXED"] = os.environ.get(
        "VERICORE_COB_LS_FIXED", os.environ.get("COB_LS_FIXED", "1")
    )
    env["PYTHONIOENCODING"] = "utf-8"
    env["TMPDIR"] = str(ws)
    env["TEMP"] = str(ws)
    env["TMP"] = str(ws)
    if extra:
        env.update(extra)
    return env


# --------------------------------------------------------------------------- #
# Process execution
# --------------------------------------------------------------------------- #


def _rlimits(cpu_seconds: int) -> None:
    """Apply POSIX resource limits in the child process (Linux only)."""
    try:
        import resource
    except ImportError:  # pragma: no cover - non-POSIX
        return
    limits = [
        (resource.RLIMIT_AS, 512 * 1024 * 1024),
        (resource.RLIMIT_CPU, cpu_seconds),
        (resource.RLIMIT_FSIZE, 64 * 1024 * 1024),
        (resource.RLIMIT_NOFILE, 64),
    ]
    for name, value in limits:
        try:
            resource.setrlimit(name, (value, value))
        except (ValueError, OSError):
            pass


def _execute(
    cmd: list[str],
    *,
    cwd: Path,
    env: dict[str, str],
    timeout_s: float,
    apply_limits: bool = True,
) -> tuple[int | None, str, str, bool, int]:
    """Run ``cmd``; return ``(exit_code, stdout, stderr, timed_out, duration_ms)``."""
    start = time.monotonic()
    preexec = None
    if apply_limits and os.name != "nt":
        preexec = lambda: _rlimits(max(1, int(timeout_s) + 1))  # noqa: E731
    try:
        proc = subprocess.Popen(
            cmd,
            cwd=str(cwd),
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            errors="replace",
            preexec_fn=preexec,
            start_new_session=True,
        )
    except FileNotFoundError as exc:  # pragma: no cover - environment dependent
        raise RunnerError(f"could not launch {cmd[0]!r}: {exc}") from exc

    timed_out = False
    try:
        stdout, stderr = proc.communicate(timeout=timeout_s)
    except subprocess.TimeoutExpired:
        timed_out = True
        if hasattr(os, "killpg"):
            try:
                os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
            except (ProcessLookupError, PermissionError):
                proc.kill()
        else:  # pragma: no cover - Windows has no process groups here
            proc.kill()
        stdout, stderr = proc.communicate()

    duration_ms = int((time.monotonic() - start) * 1000)
    return (
        proc.returncode,
        (stdout or "")[:_MAX_CAPTURE],
        (stderr or "")[:_MAX_CAPTURE],
        timed_out,
        duration_ms,
    )


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #

_SAFE_JOB_ID = re.compile(r"^[A-Za-z0-9_-]{1,80}$")


def _validate_job_id(job_id: str) -> str:
    if not _SAFE_JOB_ID.match(job_id):
        raise RunnerError(f"invalid job id: {job_id!r}")
    return job_id


def _tmp_base() -> Path:
    return Path(os.environ.get("VERICORE_TMP", "/tmp"))


def _workspace(job_id: str) -> Path:
    return _tmp_base() / f"vericore_{_validate_job_id(job_id)}"


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _find_output(workdir: Path, input_name: str = "input.dat") -> Path | None:
    preferred = workdir / "output.dat"
    if preferred.is_file():
        return preferred
    candidates = [p for p in workdir.glob("*.dat") if p.name != input_name]
    if not candidates:
        return None
    candidates.sort(key=lambda p: p.stat().st_mtime, reverse=True)
    return candidates[0]


def _error_line(text: str, filename: str) -> int | None:
    match = re.search(rf"{re.escape(filename)}:(\d+)", text)
    if match:
        return int(match.group(1))
    match = re.search(r'File "[^"]+", line (\d+)', text)
    return int(match.group(1)) if match else None


def _reference_cache(workdir: Path) -> Path:
    return workdir / ".reference.json"


# --------------------------------------------------------------------------- #
# Public API
# --------------------------------------------------------------------------- #


def prepare_workspace(job_id: str) -> Path:
    """Create and return the per-job sandbox root."""
    root = _workspace(job_id)
    for sub in ("cobol", "python", "artifacts"):
        (root / sub).mkdir(parents=True, exist_ok=True)
    return root


def run_reference(
    job_id: str,
    cobol_path: str | Path,
    dat_path: str | Path,
    *,
    compile_timeout_s: float = DEFAULT_COMPILE_TIMEOUT_S,
    timeout_s: float = DEFAULT_RUN_TIMEOUT_S,
) -> RunResult:
    """Compile + run the reference COBOL program (cached per job)."""
    cobol_path = Path(cobol_path)
    dat_path = Path(dat_path)
    if not cobol_path.is_file():
        raise RunnerError(f"COBOL source not found: {cobol_path}")
    if not dat_path.is_file():
        raise RunnerError(f"input data not found: {dat_path}")

    root = prepare_workspace(job_id)
    workdir = root / "cobol"
    dat_hash = _sha256(dat_path)

    cache_path = _reference_cache(workdir)
    if cache_path.is_file():
        try:
            cache = json.loads(cache_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            cache = {}
        cached_output = workdir / cache.get("output", "output.dat")
        if cache.get("ok") and cache.get("input_sha256") == dat_hash and cached_output.is_file():
            return RunResult(
                stage="reference",
                ok=True,
                status=STATUS_OK,
                output_path=cached_output,
                workdir=workdir,
                cached=True,
            )

    shutil.copyfile(cobol_path, workdir / "src.cbl")
    shutil.copyfile(dat_path, workdir / "input.dat")
    (workdir / "output.dat").unlink(missing_ok=True)
    (workdir / "prog").unlink(missing_ok=True)
    cache_path.unlink(missing_ok=True)

    cobc, extra_args, extra_env = _cobc_invocation()
    env = _sandbox_env(root, extra_env)

    code, stdout, stderr, timed_out, duration = _execute(
        [cobc, "-x", "-o", "prog", *extra_args, "src.cbl"],
        cwd=workdir,
        env=env,
        timeout_s=compile_timeout_s,
        apply_limits=False,
    )

    if timed_out:
        return RunResult("reference", False, STATUS_TIMEOUT, code, stdout, stderr,
                         None, duration, workdir)
    if code != 0:
        return RunResult(
            "reference", False, STATUS_COMPILE_ERROR, code, stdout, stderr,
            None, duration, workdir, _error_line(stderr, "src.cbl"),
        )

    code, stdout, stderr, timed_out, duration = _execute(
        ["./prog"],
        cwd=workdir,
        env=env,
        timeout_s=timeout_s,
    )

    if timed_out:
        return RunResult("reference", False, STATUS_TIMEOUT, code, stdout, stderr,
                         None, duration, workdir)
    if code != 0:
        return RunResult("reference", False, STATUS_COBOL_RUNTIME, code, stdout, stderr,
                         None, duration, workdir)

    output = _find_output(workdir)
    if output is None:
        return RunResult("reference", False, STATUS_OUTPUT_MISSING, code, stdout, stderr,
                         None, duration, workdir)

    cache_path.write_text(
        json.dumps({"ok": True, "output": output.name, "input_sha256": dat_hash}),
        encoding="utf-8",
    )
    return RunResult("reference", True, STATUS_OK, code, stdout, stderr,
                     output, duration, workdir)


def run_candidate(
    job_id: str,
    python_code: str,
    dat_path: str | Path,
    *,
    timeout_s: float = DEFAULT_RUN_TIMEOUT_S,
) -> RunResult:
    """Write + run the generated Python candidate."""
    dat_path = Path(dat_path)
    if not dat_path.is_file():
        raise RunnerError(f"input data not found: {dat_path}")

    root = prepare_workspace(job_id)
    workdir = root / "python"
    (workdir / "gen.py").write_text(python_code, encoding="utf-8")
    shutil.copyfile(dat_path, workdir / "input.dat")
    (workdir / "output.dat").unlink(missing_ok=True)

    env = _sandbox_env(root)
    code, stdout, stderr, timed_out, duration = _execute(
        [sys.executable, "gen.py"],
        cwd=workdir,
        env=env,
        timeout_s=timeout_s,
    )

    if timed_out:
        return RunResult("candidate", False, STATUS_TIMEOUT, code, stdout, stderr,
                         None, duration, workdir)
    if code != 0:
        return RunResult(
            "candidate", False, STATUS_PYTHON_RUNTIME, code, stdout, stderr,
            None, duration, workdir, _error_line(stderr, "gen.py"),
        )

    output = _find_output(workdir)
    if output is None:
        return RunResult("candidate", False, STATUS_OUTPUT_MISSING, code, stdout, stderr,
                         None, duration, workdir)

    return RunResult("candidate", True, STATUS_OK, code, stdout, stderr,
                     output, duration, workdir)


def cleanup(job_id: str) -> None:
    """Remove the per-job sandbox."""
    shutil.rmtree(_workspace(job_id), ignore_errors=True)
