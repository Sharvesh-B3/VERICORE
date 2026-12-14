"""VERICORE FastAPI backend (Person 1).

Endpoints
---------
POST /api/modernize                 COBOL + data -> layout -> Gemini -> verify
POST /api/jobs/{job_id}/reverify    human-edited Python -> verify (zero tokens)
POST /api/jobs/{job_id}/review      record APPROVED / REJECTED per block
GET  /api/jobs/{job_id}             rehydrate a job after a page reload
GET  /api/jobs/{job_id}/artifacts/{filename}
                                    raw diff.csv / diff.json from the sandbox
GET  /api/jobs/{job_id}/export      ZIP: verified.py + parity.json + parity.csv
GET  /api/samples                   Vikas's sample manifest / directory scan
GET  /api/benchmark                 pre-computed baseline vs VERICORE results
GET  /api/health                    toolchain + model readiness

Run from the repository root with::

    uvicorn backend.main:app --reload --port 8000
"""

from __future__ import annotations

import csv
import io
import json
import logging
import os
import re
import shutil
import zipfile
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from fastapi import FastAPI, File, Form, Request, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, Response
from starlette.exceptions import HTTPException as StarletteHTTPException

# Load backend/.env *before* importing our own modules: gemini_client reads its
# model / retry / fake-mode settings from the environment at import time.
load_dotenv(Path(__file__).with_name(".env"))

from . import database, gemini_client, layout_parser, pipeline, schemas  # noqa: E402

LOGGER = logging.getLogger("vericore.api")

REPO_ROOT = Path(__file__).resolve().parent.parent
SAMPLES_DIR = Path(os.getenv("VERICORE_SAMPLES_DIR") or (REPO_ROOT / "samples")).resolve()
BENCHMARK_PATH = Path(
    os.getenv("VERICORE_BENCHMARK_PATH") or (REPO_ROOT / "benchmarks" / "results.json")
).resolve()


def _env_int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, str(default)))
    except ValueError:
        return default


MAX_UPLOAD_BYTES = _env_int("VERICORE_MAX_UPLOAD_BYTES", 5 * 1024 * 1024)
CORS_ORIGINS = [
    origin.strip()
    for origin in os.getenv(
        "VERICORE_CORS_ORIGINS",
        "http://localhost:5173,http://127.0.0.1:5173,http://localhost:4173",
    ).split(",")
    if origin.strip()
]

_STATUS_HTTP = {
    "PENDING": 202,
    "OK": 200,
    "BYTE_DRIFT": 200,
    "LENGTH_SHIFT": 200,
    "INPUT_INVALID": 400,
    "COBOL_COMPILE_ERROR": 422,
    "COBOL_RUNTIME_ERROR": 422,
    "PYTHON_RUNTIME_ERROR": 422,
    "TIMEOUT": 422,
    "OUTPUT_MISSING": 500,
    "GEMINI_ERROR": 502,
    "GEMINI_RATE_LIMITED": 429,
    "GEMINI_INVALID_OUTPUT": 502,
    "FAILED": 500,
}

_MODULE_RE = re.compile(r"PROGRAM-ID\.\s*([A-Z0-9][A-Z0-9-]*)", re.IGNORECASE)


@asynccontextmanager
async def lifespan(_: FastAPI):
    database.init_db()
    yield


app = FastAPI(title="VERICORE API", version="1.0.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# --------------------------------------------------------------------------- #
# Small helpers
# --------------------------------------------------------------------------- #


class RequestError(Exception):
    def __init__(self, status_code: int, kind: str, message: str, detail: str = ""):
        super().__init__(message)
        self.status_code = status_code
        self.kind = kind
        self.message = message
        self.detail = detail


def _error_response(
    status_code: int,
    kind: str,
    message: str,
    *,
    detail: str = "",
    stage: str = "request",
    line: int | None = None,
    job_id: str | None = None,
) -> JSONResponse:
    payload: dict[str, Any] = {}
    error = schemas.ApiError(
        kind=kind,
        stage=stage,
        message=message,
        detail=detail[:4000],
        line=line,
    ).model_dump(mode="json")
    # ``error`` is the frozen envelope; ``errors`` is the flat array the demo
    # frontend reads (frontend/src/api.js ``readErrors``).
    payload["error"] = error
    payload["errors"] = [error]
    if job_id:
        payload["job_id"] = job_id
    return JSONResponse(payload, status_code=status_code)


@app.exception_handler(RequestValidationError)
async def _validation_error(_: Request, exc: RequestValidationError) -> JSONResponse:
    """Keep malformed requests on the frozen ``{"error": {...}}`` shape."""

    return _error_response(
        422,
        "INPUT_INVALID",
        "Request failed validation",
        detail=json.dumps(exc.errors(), default=str)[:4000],
    )


@app.exception_handler(StarletteHTTPException)
async def _http_error(_: Request, exc: StarletteHTTPException) -> JSONResponse:
    """Unknown routes and framework-level HTTP errors use the same envelope."""

    if exc.status_code == 404:
        kind = "NOT_FOUND"
    elif exc.status_code < 500:
        kind = "INPUT_INVALID"
    else:
        kind = "FAILED"
    return _error_response(exc.status_code, kind, str(exc.detail), stage="request")


@app.exception_handler(Exception)
async def _unhandled_error(request: Request, exc: Exception) -> JSONResponse:
    """Never leak a stack trace as HTML to the frontend."""

    LOGGER.exception("unhandled error on %s %s", request.method, request.url.path)
    return _error_response(
        500,
        "FAILED",
        "Unhandled server error",
        detail=f"{type(exc).__name__}: {exc}",
        stage="server",
    )


def _job_row(job_id: str) -> dict | None:
    try:
        return database.get_job_row(job_id)
    except ValueError:
        return None


def _json_job(job_id: str, status_code: int | None = None) -> JSONResponse:
    job = _build_job_response(job_id)
    if job is None:
        return _error_response(404, "NOT_FOUND", f"job {job_id!r} does not exist")
    return JSONResponse(
        schemas.wire_payload(job),
        status_code=status_code if status_code is not None else _STATUS_HTTP.get(job.status, 200),
    )


def _build_job_response(job_id: str) -> schemas.JobResponse | None:
    row = _job_row(job_id)
    if row is None:
        return None

    version = database.get_latest_version(job_id)
    run = database.get_latest_verification(job_id)
    report = (run or {}).get("report") or {}

    translation = (
        schemas.TranslationBlock.model_validate(version["translation"])
        if version and version.get("translation")
        else None
    )
    telemetry = (
        schemas.Telemetry.model_validate(version["telemetry"])
        if version and version.get("telemetry")
        else None
    )
    verification = (
        schemas.VerificationBlock.model_validate(report["verification"])
        if report.get("verification")
        else None
    )
    if translation is not None:
        schemas.apply_signoff_requirements(translation, verification)

    decisions = [
        schemas.ReviewDecision.model_validate(item)
        for item in database.list_reviews(job_id)
    ]
    review = schemas.build_review_state(translation, decisions)

    errors = [
        schemas.ApiError.model_validate(item) for item in (report.get("errors") or [])
    ]
    if not errors and row.get("last_error"):
        errors = [schemas.ApiError.model_validate(row["last_error"])]

    layout_json = _with_display_source(
        report.get("layout") or row.get("output_layout"), row.get("output_layout")
    )
    input_layout_json = _with_display_source(
        report.get("input_layout") or row.get("input_layout"), row.get("input_layout")
    )

    cobol_source: str | None = None
    cbl_path = row.get("cbl_path")
    if cbl_path:
        try:
            cobol_source = Path(cbl_path).read_text(encoding="utf-8", errors="replace")
        except OSError:
            cobol_source = None

    return schemas.JobResponse(
        job_id=row["job_id"],
        module_name=row["module_name"],
        sample_id=row.get("sample_id"),
        created_at=row["created_at"],
        updated_at=row.get("updated_at"),
        status=row["status"],
        version_no=version["version_no"] if version else None,
        cobol_source=cobol_source,
        translation=translation,
        telemetry=telemetry,
        layout=schemas.LayoutBlock.model_validate(layout_json) if layout_json else None,
        input_layout=(
            schemas.LayoutBlock.model_validate(input_layout_json)
            if input_layout_json
            else None
        ),
        layout_source=report.get("layout_source"),
        verification=verification,
        reference=(
            schemas.RunBlock.model_validate(report["reference"])
            if report.get("reference")
            else None
        ),
        candidate=(
            schemas.RunBlock.model_validate(report["candidate"])
            if report.get("candidate")
            else None
        ),
        errors=errors,
        review=review,
        versions=[
            schemas.VersionSummary.model_validate(item)
            for item in database.list_versions(job_id)
        ],
    )


def _module_name(source: str, fallback: str) -> str:
    match = _MODULE_RE.search(source)
    return match.group(1).upper() if match else fallback.upper()


def _source_display_name(cbl: UploadFile | None, module_name: str) -> str:
    """Name shown in the UI layout chip.

    Sandboxed inputs are always written as ``source.cbl``; the interface should
    display the file the user actually chose (or ``<MODULE>.cbl`` for the
    bundled samples) instead of leaking the sandbox name.
    """

    uploaded = (getattr(cbl, "filename", "") or "").replace("\\", "/").rsplit("/", 1)[-1]
    return uploaded or f"{module_name or 'program'}.cbl"


def _with_display_source(layout: dict | None, stored: dict | None) -> dict | None:
    """Keep the pipeline's byte mapping but restore the user-facing filename.

    ``pipeline.verify_job`` re-parses the sandbox copy, whose ``source_file`` is
    always ``source.cbl``; the job row keeps the display name captured at upload.
    """

    name = (stored or {}).get("source_file")
    if layout and name and layout.get("source_file") != name:
        return {**layout, "source_file": name}
    return layout


def _parse_layouts(cbl_path: Path) -> tuple[Any, Any]:
    try:
        output_layout = layout_parser.parse_cobol(cbl_path, assign_contains="output")
    except layout_parser.LayoutError:
        output_layout = layout_parser.parse_cobol(cbl_path)
    try:
        input_layout = layout_parser.parse_cobol(cbl_path, assign_contains="input")
    except layout_parser.LayoutError:
        input_layout = output_layout
    return output_layout, input_layout


def _sample_records(dat_path: Path, limit: int = 3) -> list[str]:
    records: list[str] = []
    for chunk in dat_path.read_bytes().split(b"\n"):
        if not chunk:
            continue
        records.append(chunk.decode("ascii", errors="replace").rstrip("\r"))
        if len(records) >= limit:
            break
    return records


def _read_csv_artifact(result: dict) -> str | None:
    artifacts = (result.get("verification") or {}).get("artifacts") or {}
    path = artifacts.get("diff_csv")
    if not path:
        return None
    candidate = Path(path)
    if not candidate.is_file():
        return None
    try:
        return candidate.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None


def _diff_csv(verification: schemas.VerificationBlock) -> str:
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(
        [
            "record_index",
            "kind",
            "byte_start",
            "byte_end",
            "field_name",
            "expected_raw",
            "actual_raw",
            "expected_value",
            "actual_value",
        ]
    )
    for diff in verification.diffs:
        writer.writerow(
            [
                diff.record_index,
                diff.kind,
                diff.byte_start,
                diff.byte_end,
                diff.field_name or "",
                diff.expected_raw or "",
                diff.actual_raw or "",
                diff.expected_value or "",
                diff.actual_value or "",
            ]
        )
    return buffer.getvalue()


# Raw verifier artifacts exposed to the UI. The whitelist is also the only
# thing standing between a request and the filesystem: unknown names 404
# before any path is built.
_ARTIFACT_TYPES = {
    "diff.csv": ("diff_csv", "text/csv"),
    "diff.json": ("diff_json", "application/json"),
}
_SAFE_JOB_ID = re.compile(r"^[A-Za-z0-9_-]{1,80}$")


def _artifact_path(job_id: str, filename: str) -> Path | None:
    """Resolve ``diff.csv`` / ``diff.json`` for a job.

    The verifier writes both files to ``$VERICORE_TMP/vericore_{job_id}/artifacts``.
    Prefer the path recorded with the verification report so old jobs keep
    working after a tmp-directory change, and fall back to the canonical spot.
    """
    entry = _ARTIFACT_TYPES.get(filename)
    if entry is None or not _SAFE_JOB_ID.match(job_id):
        return None

    stored_key = entry[0]
    run = database.get_latest_verification(job_id) or {}
    artifacts = ((run.get("report") or {}).get("verification") or {}).get("artifacts") or {}
    candidates: list[Path] = []
    if artifacts.get(stored_key):
        candidates.append(Path(artifacts[stored_key]))
    candidates.append(
        Path(os.environ.get("VERICORE_TMP", "/tmp"))
        / f"vericore_{job_id}"
        / "artifacts"
        / filename
    )

    for candidate in candidates:
        try:
            if candidate.is_file():
                return candidate
        except OSError:
            continue
    return None


def _cobc_path() -> str | None:
    override = os.getenv("VERICORE_COBC", "").strip()
    if override:
        return override
    prefix = Path(
        os.getenv("VERICORE_GNucOBOL_PREFIX") or (Path.home() / ".local" / "gnucobol")
    )
    local = prefix / "usr" / "bin" / "cobc"
    if local.is_file():
        return str(local)
    return shutil.which("cobc")


# --------------------------------------------------------------------------- #
# Input resolution
# --------------------------------------------------------------------------- #


def _read_upload(upload: UploadFile, label: str) -> bytes:
    payload = upload.file.read(MAX_UPLOAD_BYTES + 1)
    if len(payload) > MAX_UPLOAD_BYTES:
        raise RequestError(
            413,
            "INPUT_INVALID",
            f"{label} exceeds the {MAX_UPLOAD_BYTES // 1024} KB upload limit",
        )
    if not payload:
        raise RequestError(400, "INPUT_INVALID", f"{label} is empty")
    return payload


def _manifest_samples() -> list[dict] | None:
    for filename in ("manifest.json", "samples.json"):
        path = SAMPLES_DIR / filename
        if not path.is_file():
            continue
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if isinstance(payload, dict):
            payload = payload.get("samples")
        if isinstance(payload, list):
            return [item for item in payload if isinstance(item, dict)]
    return None


# ``frontend/src/samples.js`` hardcodes its own sample ids; map them onto the
# ids Vikas uses in ``samples/manifest.json``.
SAMPLE_ALIASES = {
    "demo": "ROUNDING_DEFECT_DEMO",
    "roundingdemo": "ROUNDING_DEFECT_DEMO",
    "roundingdefectdemo": "ROUNDING_DEFECT_DEMO",
}


def _sample_key(value: str) -> str:
    """Case/punctuation-insensitive key: ``cbtrn02c`` == ``CBTRN02C``."""

    return re.sub(r"[^a-z0-9]", "", value.lower())


def _candidate_paths(name: str) -> list[Path]:
    """Manifest paths are repo-root relative; accept samples-relative too."""

    raw = Path(str(name))
    if raw.is_absolute():
        return [raw]
    return [REPO_ROOT / raw, SAMPLES_DIR / raw]


def _locate(name: str) -> Path | None:
    return next((path for path in _candidate_paths(name) if path.is_file()), None)


def _public_sample(entry: dict) -> dict:
    """Normalize one manifest entry to the ``/api/samples`` shape."""

    cbl_name = entry.get("cbl") or entry.get("cbl_path")
    dat_name = entry.get("dat") or entry.get("dat_path")
    public = dict(entry)
    public.setdefault("id", entry.get("sample_id") or entry.get("name"))
    public["cbl"] = cbl_name
    public["dat"] = dat_name
    public["available"] = bool(
        cbl_name
        and dat_name
        and _locate(str(cbl_name)) is not None
        and _locate(str(dat_name)) is not None
    )
    return public


def _load_sample(sample_id: str) -> tuple[bytes, bytes, str]:
    safe = re.sub(r"[^A-Za-z0-9_.-]", "", sample_id)
    if not safe:
        raise RequestError(400, "INPUT_INVALID", "sample_id contains no usable characters")

    tried: list[str] = []
    wanted = _sample_key(SAMPLE_ALIASES.get(_sample_key(safe), safe))

    def resolve(entry: dict) -> tuple[bytes, bytes, str] | None:
        cbl_name = entry.get("cbl") or entry.get("cbl_path") or entry.get("program")
        dat_name = entry.get("dat") or entry.get("dat_path") or entry.get("input")
        if not cbl_name or not dat_name:
            return None
        tried.extend(str(path) for path in _candidate_paths(str(cbl_name)))
        tried.extend(str(path) for path in _candidate_paths(str(dat_name)))
        cbl_path = _locate(str(cbl_name))
        dat_path = _locate(str(dat_name))
        if cbl_path is not None and dat_path is not None:
            hint = str(entry.get("id") or safe)
            return cbl_path.read_bytes(), dat_path.read_bytes(), hint
        return None

    for entry in _manifest_samples() or []:
        identifiers = {
            entry.get("id"),
            entry.get("sample_id"),
            entry.get("name"),
            Path(str(entry.get("cbl") or entry.get("cbl_path") or "")).stem,
        }
        if any(name and _sample_key(str(name)) == wanted for name in identifiers):
            resolved = resolve(entry)
            if resolved is not None:
                return resolved

    directory = SAMPLES_DIR / safe
    candidates = [
        (directory / "program.cbl", directory / "input.dat"),
        (directory / "source.cbl", directory / "input.dat"),
        (directory / f"{safe}.cbl", directory / "input.dat"),
        (directory / "program.cbl", directory / "data" / "input.dat"),
        (SAMPLES_DIR / f"{safe}.cbl", SAMPLES_DIR / f"{safe}.dat"),
        (SAMPLES_DIR / "cobol" / f"{safe}.cbl", SAMPLES_DIR / "data" / f"{safe}.dat"),
    ]
    for cbl_path, dat_path in candidates:
        tried.append(f"{cbl_path} + {dat_path}")
        if cbl_path.is_file() and dat_path.is_file():
            return cbl_path.read_bytes(), dat_path.read_bytes(), safe

    raise RequestError(
        404,
        "NOT_FOUND",
        f"sample {sample_id!r} was not found",
        detail="Tried:\n" + "\n".join(dict.fromkeys(tried)),
    )


def _resolve_inputs(
    cbl: UploadFile | None,
    dat: UploadFile | None,
    sample_id: str | None,
) -> tuple[bytes, bytes, str]:
    if sample_id:
        if cbl is not None or dat is not None:
            raise RequestError(
                400,
                "INPUT_INVALID",
                "Provide either sample_id or .cbl/.dat uploads, not both",
            )
        return _load_sample(sample_id.strip())

    if cbl is None or dat is None:
        raise RequestError(
            400,
            "INPUT_INVALID",
            "Both a .cbl source and a .dat input file are required (or pass sample_id)",
        )

    cbl_bytes = _read_upload(cbl, "COBOL source")
    dat_bytes = _read_upload(dat, "input data")
    module_hint = Path(cbl.filename or "program.cbl").stem
    return cbl_bytes, dat_bytes, module_hint


# --------------------------------------------------------------------------- #
# Routes
# --------------------------------------------------------------------------- #


@app.get("/api/health")
def health() -> dict:
    cobc = _cobc_path()
    return {
        "status": "ok" if cobc else "degraded",
        "model": gemini_client.MODEL,
        "fallback_models": gemini_client.FALLBACK_MODELS,
        "prompt_version": gemini_client.PROMPT_VERSION,
        "gemini_key_present": bool(os.getenv("GEMINI_API_KEY", "").strip()),
        "fake_gemini": gemini_client.FAKE_MODE,
        "cobc": cobc,
        "database": str(database.DB_PATH),
        "samples_dir": str(SAMPLES_DIR),
        "dataset_present": SAMPLES_DIR.is_dir(),
    }


@app.post("/api/modernize")
def modernize(
    cbl: UploadFile | None = File(None),
    dat: UploadFile | None = File(None),
    cobol_file: UploadFile | None = File(None),
    dat_file: UploadFile | None = File(None),
    data_file: UploadFile | None = File(None),
    sample_id: str | None = Form(None),
):
    # Accept every multipart spelling used by the team: the backend's own
    # ``cbl``/``dat``, the UI's ``cobol_file``/``dat_file``, and the
    # evaluator's ``cobol_file``/``data_file``.
    cbl = cbl or cobol_file
    dat = dat or dat_file or data_file
    try:
        cbl_bytes, dat_bytes, module_hint = _resolve_inputs(cbl, dat, sample_id)
    except RequestError as exc:
        return _error_response(exc.status_code, exc.kind, exc.message, detail=exc.detail)

    job_id = database.new_job_id()
    cbl_path, dat_path = database.save_job_inputs(job_id, cbl_bytes, dat_bytes)
    source_text = cbl_path.read_text(encoding="utf-8", errors="replace")
    module_name = _module_name(source_text, module_hint)
    database.create_job(
        job_id=job_id,
        module_name=module_name,
        sample_id=sample_id.strip() if sample_id else None,
        cbl_path=cbl_path,
        dat_path=dat_path,
    )

    try:
        output_layout, input_layout = _parse_layouts(cbl_path)
        layout_parser.validate_dat(input_layout, dat_path)
    except (layout_parser.LayoutError, layout_parser.InputInvalid) as exc:
        error = schemas.ApiError(
            kind="INPUT_INVALID", stage="layout", message=str(exc)
        ).model_dump(mode="json")
        database.set_job_status(job_id, "INPUT_INVALID", error)
        return _json_job(job_id, 400)

    output_layout_dict = output_layout.to_dict()
    input_layout_dict = input_layout.to_dict()
    display_name = _source_display_name(cbl, module_name)
    output_layout_dict["source_file"] = display_name
    input_layout_dict["source_file"] = display_name
    database.set_job_status(
        job_id,
        "PENDING",
        output_layout=output_layout_dict,
        input_layout=input_layout_dict,
    )

    try:
        translation_result = gemini_client.translate(
            cobol_source=source_text,
            filename=cbl_path.name,
            output_layout=output_layout_dict,
            input_layout=input_layout_dict,
            sample_records=_sample_records(dat_path),
        )
    except gemini_client.GeminiError as exc:
        database.set_job_status(job_id, exc.kind, exc.to_error())
        return _json_job(job_id)

    try:
        result = pipeline.verify_job(
            job_id, cbl_path, dat_path, translation_result.translation.python_code
        )
    except Exception as exc:  # noqa: BLE001 - surface sandbox/toolchain failures
        error = schemas.ApiError(
            kind="FAILED",
            stage="pipeline",
            message="Deterministic verification pipeline failed",
            detail=str(exc),
        ).model_dump(mode="json")
        database.set_job_status(job_id, "FAILED", error)
        return _json_job(job_id, 500)

    verification = (
        schemas.VerificationBlock.model_validate(result["verification"])
        if result.get("verification")
        else None
    )
    schemas.apply_signoff_requirements(translation_result.translation, verification)

    version_no = database.add_version(
        job_id,
        source=schemas.VersionSource.GEMINI.value,
        python_code=translation_result.translation.python_code,
        translation=translation_result.translation.model_dump(mode="json"),
        telemetry=translation_result.telemetry.model_dump(mode="json"),
    )
    database.save_verification(
        job_id, version_no, result, csv_text=_read_csv_artifact(result)
    )
    database.clear_reviews(job_id)
    database.set_job_status(job_id, str(result.get("status") or "FAILED"))
    return _json_job(job_id)


@app.get("/api/jobs/{job_id}")
def get_job(job_id: str):
    job = _build_job_response(job_id)
    if job is None:
        return _error_response(404, "NOT_FOUND", f"job {job_id!r} does not exist")
    return JSONResponse(schemas.wire_payload(job), status_code=_STATUS_HTTP.get(job.status, 200))


@app.post("/api/jobs/{job_id}/reverify")
def reverify(job_id: str, body: schemas.ReverifyRequest):
    row = _job_row(job_id)
    if row is None:
        return _error_response(404, "NOT_FOUND", f"job {job_id!r} does not exist")

    latest = database.get_latest_version(job_id)
    if latest is None or not latest.get("translation"):
        return _error_response(
            409,
            "NO_TRANSLATION",
            "This job has no Gemini translation to re-verify yet",
            job_id=job_id,
        )

    python_code = body.python_code
    if not python_code.strip():
        return _error_response(
            422, "INPUT_INVALID", "python_code must not be blank", job_id=job_id
        )

    translation = schemas.TranslationBlock.model_validate(latest["translation"])

    try:
        result = pipeline.verify_job(job_id, row["cbl_path"], row["dat_path"], python_code)
    except Exception as exc:  # noqa: BLE001
        error = schemas.ApiError(
            kind="FAILED",
            stage="pipeline",
            message="Deterministic verification pipeline failed",
            detail=str(exc),
        ).model_dump(mode="json")
        database.set_job_status(job_id, "FAILED", error)
        return _json_job(job_id, 500)

    translation.python_code = python_code
    verification = (
        schemas.VerificationBlock.model_validate(result["verification"])
        if result.get("verification")
        else None
    )
    schemas.apply_signoff_requirements(translation, verification)

    version_no = database.add_version(
        job_id,
        source=schemas.VersionSource.HUMAN.value,
        python_code=python_code,
        translation=translation.model_dump(mode="json"),
        telemetry=latest.get("telemetry"),
    )
    database.save_verification(
        job_id, version_no, result, csv_text=_read_csv_artifact(result)
    )
    # A new code version invalidates every prior human decision.
    database.clear_reviews(job_id)
    database.set_job_status(job_id, str(result.get("status") or "FAILED"))
    return _json_job(job_id)


@app.post("/api/jobs/{job_id}/review", response_model=schemas.ReviewResponse)
def review(job_id: str, body: schemas.ReviewRequest):
    row = _job_row(job_id)
    if row is None:
        return _error_response(404, "NOT_FOUND", f"job {job_id!r} does not exist")

    latest = database.get_latest_version(job_id)
    if latest is None or not latest.get("translation"):
        return _error_response(
            409,
            "NO_TRANSLATION",
            "This job has no translation blocks to review",
            job_id=job_id,
        )

    translation = schemas.TranslationBlock.model_validate(latest["translation"])
    known_blocks = {entry.block_id for entry in translation.traceability_map}
    if body.block_id not in known_blocks:
        return _error_response(
            422,
            "UNKNOWN_BLOCK",
            f"block {body.block_id!r} is not part of this job",
            detail=f"Known blocks: {', '.join(sorted(known_blocks))}",
            job_id=job_id,
        )

    database.upsert_review(
        job_id,
        block_id=body.block_id,
        decision=body.resolved_decision.value,
        comment=body.comment,
        reviewer=body.reviewer,
    )
    job = _build_job_response(job_id)
    assert job is not None
    return {"job_id": job_id, "review": job.review}


@app.get("/api/jobs/{job_id}/artifacts/{filename}")
def artifact(job_id: str, filename: str):
    """Serve the full, untruncated verifier receipts for a job.

    The JSON payload truncates large diff lists; these are the files the
    verifier wrote next to the run (``diff.csv`` / ``diff.json``).
    """
    row = _job_row(job_id)
    if row is None:
        return _error_response(404, "NOT_FOUND", f"job {job_id!r} does not exist")

    entry = _ARTIFACT_TYPES.get(filename)
    if entry is None:
        return _error_response(
            404,
            "NOT_FOUND",
            f"unknown artifact {filename!r}",
            detail="Available artifacts: diff.csv, diff.json",
            job_id=job_id,
        )

    path = _artifact_path(job_id, filename)
    if path is None:
        return _error_response(
            404,
            "NOT_FOUND",
            f"{filename} is not available for job {job_id!r}",
            detail="Re-run verification to regenerate the sandbox artifacts",
            job_id=job_id,
        )

    return FileResponse(
        path,
        media_type=entry[1],
        filename=f"vericore_{job_id}_{filename}",
        headers={"Cache-Control": "no-store"},
    )


@app.get("/api/jobs/{job_id}/export")
def export(job_id: str):
    job = _build_job_response(job_id)
    if job is None:
        return _error_response(404, "NOT_FOUND", f"job {job_id!r} does not exist")

    if job.translation is None or job.verification is None:
        return _error_response(
            409, "EXPORT_NOT_READY", "This job has no verified code to export", job_id=job_id
        )
    if job.verification.status != "OK":
        return _error_response(
            409,
            "PARITY_INCOMPLETE",
            "Export requires 100% byte parity",
            detail=f"Current parity status: {job.verification.status}",
            job_id=job_id,
        )
    if not job.review.all_resolved:
        return _error_response(
            409,
            "REVIEW_INCOMPLETE",
            "Human sign-off is still pending",
            detail="Pending blocks: " + ", ".join(job.review.pending_block_ids),
            job_id=job_id,
        )

    run = database.get_latest_verification(job_id) or {}
    csv_text = run.get("csv_text") or _diff_csv(job.verification)
    parity = {
        "job_id": job.job_id,
        "module_name": job.module_name,
        "verified_at": database.now_iso(),
        "status": job.status,
        "verification": job.verification.model_dump(mode="json"),
        "telemetry": job.telemetry.model_dump(mode="json") if job.telemetry else None,
        "review": job.review.model_dump(mode="json"),
        "traceability_map": [
            entry.model_dump(mode="json") for entry in job.translation.traceability_map
        ],
    }

    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr(f"{job.module_name}.py", job.translation.python_code)
        archive.writestr(
            "parity.json", json.dumps(parity, indent=2, ensure_ascii=False)
        )
        archive.writestr("parity.csv", csv_text)
    filename = re.sub(r"[^A-Za-z0-9_.-]", "_", job.module_name or job.job_id)
    return Response(
        content=buffer.getvalue(),
        media_type="application/zip",
        headers={
            "Content-Disposition": (
                f'attachment; filename="vericore_{filename}_{job.job_id}_verified.zip"'
            )
        },
    )


@app.get("/api/samples")
def samples() -> dict:
    manifest = _manifest_samples()
    if manifest is not None:
        return {"samples": [_public_sample(entry) for entry in manifest]}
    return {"samples": _scan_samples()}


def _scan_samples() -> list[dict]:
    if not SAMPLES_DIR.is_dir():
        return []
    found: list[dict] = []
    for cbl_path in sorted(SAMPLES_DIR.rglob("*.cbl")):
        dat_path = cbl_path.with_suffix(".dat")
        if not dat_path.is_file():
            dat_path = cbl_path.parent / "input.dat"
        found.append(
            {
                "id": cbl_path.stem,
                "name": cbl_path.stem,
                "cbl": cbl_path.relative_to(SAMPLES_DIR).as_posix(),
                "dat": (
                    dat_path.relative_to(SAMPLES_DIR).as_posix()
                    if dat_path.is_file()
                    else None
                ),
                "available": dat_path.is_file(),
            }
        )
    return found


def _benchmark_rows(payload: dict) -> list[dict[str, Any]]:
    """Project ``benchmarks/results.json`` onto the KPI table the UI renders."""

    summary = payload.get("summary") or {}
    cases = payload.get("benchmarks") or []

    def average(field: str) -> float | None:
        values = [case.get(field) for case in cases if isinstance(case.get(field), (int, float))]
        return sum(values) / len(values) if values else None

    def total(field: str) -> int:
        return sum(int(case.get(field) or 0) for case in cases)

    def usd(value: float | None) -> str:
        return f"${value:.3f}" if value is not None else "—"

    def pct(value: Any) -> float | None:
        return float(value) if isinstance(value, (int, float)) else None

    parity_ms = summary.get("vericore_avg_time_to_parity_ms")
    time_to_parity = (
        f"{float(parity_ms) / 1000:.1f} s" if isinstance(parity_ms, (int, float)) else "—"
    )

    return [
        {
            "metric": "Record Parity %",
            "baseline": pct(summary.get("baseline_avg_record_parity_pct")),
            "vericore": pct(summary.get("vericore_avg_record_parity_pct")),
            "unit": "%",
            "pct": True,
        },
        {
            "metric": "Field Parity %",
            "baseline": pct(summary.get("baseline_avg_field_parity_pct")),
            "vericore": pct(summary.get("vericore_avg_field_parity_pct")),
            "unit": "%",
            "pct": True,
        },
        {
            "metric": "Injected-Defect Detection Rate",
            "baseline": pct(summary.get("baseline_defect_detection_rate_pct")),
            "vericore": pct(summary.get("vericore_defect_detection_rate_pct")),
            "unit": "%",
            "pct": True,
        },
        {
            "metric": "Time-to-Parity",
            "baseline": "Never (no loop)",
            "vericore": time_to_parity,
            "unit": "",
        },
        {
            "metric": "Tokens",
            "baseline": f"{total('baseline_tokens'):,}",
            "vericore": f"{total('vericore_tokens'):,} + 0 on re-verify",
            "unit": "",
        },
        {
            "metric": "Cost per Module",
            "baseline": usd(average("baseline_cost_usd")),
            "vericore": usd(average("vericore_cost_usd")),
            "unit": "",
        },
    ]


@app.get("/api/benchmark")
def benchmark() -> dict:
    if not BENCHMARK_PATH.is_file():
        return {"available": False, "rows": [], "benchmarks": [], "results": []}
    try:
        payload = json.loads(BENCHMARK_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        return {
            "available": False,
            "rows": [],
            "benchmarks": [],
            "results": [],
            "error": str(exc),
        }
    if not isinstance(payload, dict):
        payload = {"benchmarks": payload}
    cases = payload.get("benchmarks") or payload.get("results") or []
    return {
        "available": True,
        "source": BENCHMARK_PATH.name,
        "summary": payload.get("summary") or {},
        "rows": _benchmark_rows({**payload, "benchmarks": cases}),
        "benchmarks": cases,
        "results": cases,
    }
