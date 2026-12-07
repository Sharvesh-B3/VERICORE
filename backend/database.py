"""SQLite persistence for VERICORE.

One connection per request (FastAPI runs sync endpoints in a thread pool), WAL
mode for concurrent reads, and JSON blobs for the frozen contract fragments.
Job inputs are written to ``backend/data/jobs/<job_id>/`` so a reloaded page or
``/reverify`` never depends on the browser still holding the upload.
"""

from __future__ import annotations

import json
import os
import re
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

_SAFE_JOB_ID = re.compile(r"^[A-Za-z0-9_-]{1,80}$")

DATA_DIR = Path(
    os.getenv("VERICORE_DATA_DIR")
    or (Path(__file__).resolve().parent / "data")
).resolve()
JOBS_DIR = DATA_DIR / "jobs"
DB_PATH = Path(
    os.getenv("VERICORE_DB_PATH") or (DATA_DIR / "vericore.db")
).resolve()

_SCHEMA = """
CREATE TABLE IF NOT EXISTS jobs (
    job_id             TEXT PRIMARY KEY,
    module_name        TEXT NOT NULL,
    sample_id          TEXT,
    cbl_path           TEXT NOT NULL,
    dat_path           TEXT NOT NULL,
    status             TEXT NOT NULL DEFAULT 'PENDING',
    output_layout_json TEXT,
    input_layout_json  TEXT,
    last_error_json    TEXT,
    current_version_no INTEGER NOT NULL DEFAULT 0,
    created_at         TEXT NOT NULL,
    updated_at         TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS versions (
    job_id           TEXT NOT NULL,
    version_no       INTEGER NOT NULL,
    source           TEXT NOT NULL,
    python_code      TEXT NOT NULL,
    translation_json TEXT,
    telemetry_json   TEXT,
    created_at       TEXT NOT NULL,
    PRIMARY KEY (job_id, version_no),
    FOREIGN KEY (job_id) REFERENCES jobs(job_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS verifications (
    id                 INTEGER PRIMARY KEY AUTOINCREMENT,
    job_id             TEXT NOT NULL,
    version_no         INTEGER NOT NULL,
    status             TEXT NOT NULL,
    record_parity_pct  REAL,
    field_parity_pct   REAL,
    report_json        TEXT NOT NULL,
    csv_text           TEXT,
    created_at         TEXT NOT NULL,
    FOREIGN KEY (job_id) REFERENCES jobs(job_id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_verifications_job
    ON verifications(job_id, version_no);

CREATE TABLE IF NOT EXISTS reviews (
    job_id     TEXT NOT NULL,
    block_id   TEXT NOT NULL,
    decision   TEXT NOT NULL,
    comment    TEXT,
    reviewer   TEXT NOT NULL DEFAULT 'human',
    decided_at TEXT NOT NULL,
    PRIMARY KEY (job_id, block_id),
    FOREIGN KEY (job_id) REFERENCES jobs(job_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS gemini_cache (
    cache_key       TEXT PRIMARY KEY,
    model           TEXT NOT NULL,
    prompt_version  TEXT NOT NULL,
    translation_json TEXT NOT NULL,
    telemetry_json   TEXT NOT NULL,
    created_at       TEXT NOT NULL,
    hit_count        INTEGER NOT NULL DEFAULT 0,
    last_hit_at      TEXT
);
"""


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def new_job_id() -> str:
    return uuid.uuid4().hex[:12]


def safe_job_id(job_id: str) -> str:
    if not _SAFE_JOB_ID.match(job_id):
        raise ValueError(f"invalid job id: {job_id!r}")
    return job_id


def job_dir(job_id: str) -> Path:
    return JOBS_DIR / safe_job_id(job_id)


@contextmanager
def connection() -> Iterator[sqlite3.Connection]:
    conn = sqlite3.connect(DB_PATH, timeout=30.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    JOBS_DIR.mkdir(parents=True, exist_ok=True)
    with connection() as conn:
        conn.execute("PRAGMA journal_mode = WAL")
        conn.executescript(_SCHEMA)


def _json_dumps(value: Any | None) -> str | None:
    if value is None:
        return None
    return json.dumps(value, ensure_ascii=False)


def _json_loads(value: str | None) -> Any | None:
    if value is None:
        return None
    try:
        return json.loads(value)
    except (TypeError, ValueError):
        return None


# --------------------------------------------------------------------------- #
# Job inputs + job rows
# --------------------------------------------------------------------------- #


def save_job_inputs(job_id: str, cbl_bytes: bytes, dat_bytes: bytes) -> tuple[Path, Path]:
    directory = job_dir(job_id)
    directory.mkdir(parents=True, exist_ok=True)
    cbl_path = directory / "source.cbl"
    dat_path = directory / "input.dat"
    cbl_path.write_bytes(cbl_bytes)
    dat_path.write_bytes(dat_bytes)
    return cbl_path, dat_path


def create_job(
    *,
    job_id: str,
    module_name: str,
    sample_id: str | None,
    cbl_path: Path,
    dat_path: Path,
    output_layout: dict | None = None,
    input_layout: dict | None = None,
) -> None:
    timestamp = now_iso()
    with connection() as conn:
        conn.execute(
            """
            INSERT INTO jobs (job_id, module_name, sample_id, cbl_path, dat_path,
                              status, output_layout_json, input_layout_json,
                              created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                safe_job_id(job_id),
                module_name,
                sample_id,
                str(cbl_path),
                str(dat_path),
                "PENDING",
                _json_dumps(output_layout),
                _json_dumps(input_layout),
                timestamp,
                timestamp,
            ),
        )


def set_job_status(
    job_id: str,
    status: str,
    error: dict | None = None,
    *,
    output_layout: dict | None = None,
    input_layout: dict | None = None,
) -> None:
    sets = ["status = ?", "updated_at = ?"]
    params: list[Any] = [status, now_iso()]
    if error is not None:
        sets.append("last_error_json = ?")
        params.append(_json_dumps(error))
    elif status not in {"GEMINI_ERROR", "GEMINI_RATE_LIMITED", "GEMINI_INVALID_OUTPUT"}:
        # Clear a previous pre-pipeline error once a later stage succeeds.
        sets.append("last_error_json = NULL")
    if output_layout is not None:
        sets.append("output_layout_json = ?")
        params.append(_json_dumps(output_layout))
    if input_layout is not None:
        sets.append("input_layout_json = ?")
        params.append(_json_dumps(input_layout))
    params.append(safe_job_id(job_id))
    with connection() as conn:
        conn.execute(f"UPDATE jobs SET {', '.join(sets)} WHERE job_id = ?", params)


def get_job_row(job_id: str) -> dict | None:
    with connection() as conn:
        row = conn.execute(
            "SELECT * FROM jobs WHERE job_id = ?", (safe_job_id(job_id),)
        ).fetchone()
    if row is None:
        return None
    return {
        "job_id": row["job_id"],
        "module_name": row["module_name"],
        "sample_id": row["sample_id"],
        "cbl_path": row["cbl_path"],
        "dat_path": row["dat_path"],
        "status": row["status"],
        "output_layout": _json_loads(row["output_layout_json"]),
        "input_layout": _json_loads(row["input_layout_json"]),
        "last_error": _json_loads(row["last_error_json"]),
        "current_version_no": row["current_version_no"],
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


# --------------------------------------------------------------------------- #
# Versions
# --------------------------------------------------------------------------- #


def add_version(
    job_id: str,
    *,
    source: str,
    python_code: str,
    translation: dict | None,
    telemetry: dict | None,
) -> int:
    job_id = safe_job_id(job_id)
    timestamp = now_iso()
    with connection() as conn:
        row = conn.execute(
            "SELECT COALESCE(MAX(version_no), 0) AS current FROM versions WHERE job_id = ?",
            (job_id,),
        ).fetchone()
        version_no = int(row["current"]) + 1
        conn.execute(
            """
            INSERT INTO versions (job_id, version_no, source, python_code,
                                  translation_json, telemetry_json, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                job_id,
                version_no,
                source,
                python_code,
                _json_dumps(translation),
                _json_dumps(telemetry),
                timestamp,
            ),
        )
        conn.execute(
            "UPDATE jobs SET current_version_no = ?, updated_at = ? WHERE job_id = ?",
            (version_no, timestamp, job_id),
        )
    return version_no


def get_version(job_id: str, version_no: int) -> dict | None:
    with connection() as conn:
        row = conn.execute(
            "SELECT * FROM versions WHERE job_id = ? AND version_no = ?",
            (safe_job_id(job_id), version_no),
        ).fetchone()
    if row is None:
        return None
    return {
        "version_no": row["version_no"],
        "source": row["source"],
        "python_code": row["python_code"],
        "translation": _json_loads(row["translation_json"]),
        "telemetry": _json_loads(row["telemetry_json"]),
        "created_at": row["created_at"],
    }


def get_latest_version(job_id: str) -> dict | None:
    with connection() as conn:
        row = conn.execute(
            "SELECT * FROM versions WHERE job_id = ? ORDER BY version_no DESC LIMIT 1",
            (safe_job_id(job_id),),
        ).fetchone()
    if row is None:
        return None
    return {
        "version_no": row["version_no"],
        "source": row["source"],
        "python_code": row["python_code"],
        "translation": _json_loads(row["translation_json"]),
        "telemetry": _json_loads(row["telemetry_json"]),
        "created_at": row["created_at"],
    }


def list_versions(job_id: str) -> list[dict]:
    with connection() as conn:
        rows = conn.execute(
            "SELECT version_no, source, created_at FROM versions WHERE job_id = ? ORDER BY version_no",
            (safe_job_id(job_id),),
        ).fetchall()
    return [
        {
            "version_no": row["version_no"],
            "source": row["source"],
            "created_at": row["created_at"],
        }
        for row in rows
    ]


# --------------------------------------------------------------------------- #
# Verification runs
# --------------------------------------------------------------------------- #


def save_verification(
    job_id: str,
    version_no: int,
    result: dict,
    csv_text: str | None = None,
) -> None:
    verification = result.get("verification") or {}
    with connection() as conn:
        conn.execute(
            """
            INSERT INTO verifications (job_id, version_no, status,
                                       record_parity_pct, field_parity_pct,
                                       report_json, csv_text, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                safe_job_id(job_id),
                version_no,
                str(result.get("status") or "FAILED"),
                verification.get("record_parity_pct"),
                verification.get("field_parity_pct"),
                _json_dumps(result) or "{}",
                csv_text,
                now_iso(),
            ),
        )


def get_latest_verification(job_id: str) -> dict | None:
    with connection() as conn:
        row = conn.execute(
            "SELECT * FROM verifications WHERE job_id = ? ORDER BY version_no DESC, id DESC LIMIT 1",
            (safe_job_id(job_id),),
        ).fetchone()
    if row is None:
        return None
    return {
        "version_no": row["version_no"],
        "status": row["status"],
        "record_parity_pct": row["record_parity_pct"],
        "field_parity_pct": row["field_parity_pct"],
        "report": _json_loads(row["report_json"]) or {},
        "csv_text": row["csv_text"],
        "created_at": row["created_at"],
    }


# --------------------------------------------------------------------------- #
# Human sign-off
# --------------------------------------------------------------------------- #


def upsert_review(
    job_id: str,
    *,
    block_id: str,
    decision: str,
    comment: str | None,
    reviewer: str,
) -> None:
    with connection() as conn:
        conn.execute(
            """
            INSERT INTO reviews (job_id, block_id, decision, comment, reviewer, decided_at)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(job_id, block_id) DO UPDATE SET
                decision = excluded.decision,
                comment = excluded.comment,
                reviewer = excluded.reviewer,
                decided_at = excluded.decided_at
            """,
            (safe_job_id(job_id), block_id, decision, comment, reviewer, now_iso()),
        )


def list_reviews(job_id: str) -> list[dict]:
    with connection() as conn:
        rows = conn.execute(
            "SELECT * FROM reviews WHERE job_id = ? ORDER BY decided_at",
            (safe_job_id(job_id),),
        ).fetchall()
    return [
        {
            "block_id": row["block_id"],
            "decision": row["decision"],
            "comment": row["comment"],
            "reviewer": row["reviewer"],
            "decided_at": row["decided_at"],
        }
        for row in rows
    ]


def clear_reviews(job_id: str) -> None:
    with connection() as conn:
        conn.execute("DELETE FROM reviews WHERE job_id = ?", (safe_job_id(job_id),))


# --------------------------------------------------------------------------- #
# Gemini response cache
# --------------------------------------------------------------------------- #


def cache_get(cache_key: str) -> dict | None:
    with connection() as conn:
        row = conn.execute(
            "SELECT * FROM gemini_cache WHERE cache_key = ?", (cache_key,)
        ).fetchone()
        if row is None:
            return None
        conn.execute(
            "UPDATE gemini_cache SET hit_count = hit_count + 1, last_hit_at = ? WHERE cache_key = ?",
            (now_iso(), cache_key),
        )
    return {
        "model": row["model"],
        "prompt_version": row["prompt_version"],
        "translation": _json_loads(row["translation_json"]),
        "telemetry": _json_loads(row["telemetry_json"]),
        "hit_count": int(row["hit_count"]) + 1,
    }


def cache_put(
    cache_key: str,
    *,
    model: str,
    prompt_version: str,
    translation: dict,
    telemetry: dict,
) -> None:
    with connection() as conn:
        conn.execute(
            """
            INSERT INTO gemini_cache (cache_key, model, prompt_version,
                                      translation_json, telemetry_json, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(cache_key) DO UPDATE SET
                translation_json = excluded.translation_json,
                telemetry_json = excluded.telemetry_json,
                created_at = excluded.created_at
            """,
            (
                cache_key,
                model,
                prompt_version,
                _json_dumps(translation) or "{}",
                _json_dumps(telemetry) or "{}",
                now_iso(),
            ),
        )
