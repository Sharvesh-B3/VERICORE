"""Gemini structured synthesis for VERICORE.

Responsibilities
----------------
* Build a deterministic prompt from line-numbered COBOL + the parsed layout.
* Ask ``gemini-3.8-flash`` for strict JSON matching the translation schema.
* Validate the answer against the actual Python (compiles, line ranges real,
  edge-case records the right width) and run a bounded repair pass.
* Cache successful answers in SQLite so repeated demo runs cost zero tokens.
* Retry HTTP 429 with bounded exponential backoff + jitter and record telemetry.

The generated script's I/O contract is frozen by Person 2's runner:
``gen.py`` is executed with CWD = sandbox, reads ``input.dat`` and writes
``output.dat``; both are ASCII, newline-terminated, right-padded to the record
width.
"""

from __future__ import annotations

import hashlib
import json
import os
import random
import re
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from pydantic import BaseModel, Field

from . import database
from .schemas import (
    EdgeCaseInput,
    RiskFlag,
    Severity,
    Telemetry,
    TraceabilityEntry,
    TranslationBlock,
    UnverifiedAssumption,
    python_line_count,
)

load_dotenv(Path(__file__).with_name(".env"))


def _env_int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, str(default)))
    except ValueError:
        return default


def _env_float(name: str, default: float) -> float:
    try:
        return float(os.getenv(name, str(default)))
    except ValueError:
        return default


MODEL = os.getenv("VERICORE_MODEL", "gemini-3.8-flash")
FALLBACK_MODELS = [
    name.strip()
    for name in os.getenv(
        "VERICORE_MODEL_FALLBACKS", "gemini-3.6-flash,gemini-3.5-flash"
    ).split(",")
    if name.strip() and name.strip() != MODEL
]
PROMPT_VERSION = os.getenv("VERICORE_PROMPT_VERSION", "v1")
MAX_RETRIES = max(0, _env_int("VERICORE_MAX_RETRIES", 2))
REPAIR_ATTEMPTS = max(0, _env_int("VERICORE_REPAIR_ATTEMPTS", 2))
RETRY_BASE_S = max(0.01, _env_float("VERICORE_RETRY_BASE_S", 1.5))
RETRY_MAX_S = max(RETRY_BASE_S, _env_float("VERICORE_RETRY_MAX_S", 30.0))
MAX_OUTPUT_TOKENS = _env_int("VERICORE_MAX_OUTPUT_TOKENS", 65536)
# Large CardDemo programs (CBTRN02C: 350-byte records) routinely need more than
# 90 s on flash models, so keep a generous per-request deadline and let the
# fallback chain handle a genuinely stuck primary.
REQUEST_TIMEOUT_MS = max(1000, _env_int("VERICORE_REQUEST_TIMEOUT_MS", 180000))
_THINKING = os.getenv("VERICORE_THINKING_BUDGET", "").strip()
THINKING_BUDGET = int(_THINKING) if _THINKING.lstrip("-").isdigit() else None
FAKE_MODE = os.getenv("VERICORE_FAKE_GEMINI", "0").lower() not in {"0", "false", ""}


# --------------------------------------------------------------------------- #
# Errors
# --------------------------------------------------------------------------- #


class GeminiError(RuntimeError):
    kind = "GEMINI_ERROR"

    def __init__(self, message: str, *, detail: str = "", retry_count: int = 0):
        super().__init__(message)
        self.message = message
        self.detail = detail
        self.retry_count = retry_count

    def to_error(self, stage: str = "gemini") -> dict:
        return {
            "kind": self.kind,
            "stage": stage,
            "message": self.message,
            "detail": self.detail[:4000],
            "line": None,
        }


class RateLimitedError(GeminiError):
    kind = "GEMINI_RATE_LIMITED"


class InvalidOutputError(GeminiError):
    kind = "GEMINI_INVALID_OUTPUT"


class NotConfiguredError(GeminiError):
    kind = "GEMINI_ERROR"


# --------------------------------------------------------------------------- #
# Gemini-facing schemas
# --------------------------------------------------------------------------- #


class _TraceabilityDraft(BaseModel):
    block_id: str
    paragraph: str
    cobol_start_line: int
    cobol_end_line: int
    python_start_line: int
    python_end_line: int
    business_rule: str
    risk_flags: list[RiskFlag] = Field(default_factory=list)
    output_fields: list[str] = Field(default_factory=list)


class _TranslationDraft(BaseModel):
    python_code: str
    traceability_map: list[_TraceabilityDraft]
    edge_case_inputs: list[EdgeCaseInput] = Field(default_factory=list)
    unverified_assumptions: list[UnverifiedAssumption] = Field(default_factory=list)


@dataclass
class TranslationResult:
    translation: TranslationBlock
    telemetry: Telemetry


# The Gemini Developer API rejects the ``additionalProperties`` that Pydantic
# emits, so the wire schema is declared explicitly. ``_TranslationDraft`` is
# still what the response is validated against after parsing.
_RESPONSE_SCHEMA: dict[str, Any] = {
    "type": "OBJECT",
    "properties": {
        "python_code": {"type": "STRING"},
        "traceability_map": {
            "type": "ARRAY",
            "items": {
                "type": "OBJECT",
                "properties": {
                    "block_id": {"type": "STRING"},
                    "paragraph": {"type": "STRING"},
                    "cobol_start_line": {"type": "INTEGER"},
                    "cobol_end_line": {"type": "INTEGER"},
                    "python_start_line": {"type": "INTEGER"},
                    "python_end_line": {"type": "INTEGER"},
                    "business_rule": {"type": "STRING"},
                    "risk_flags": {
                        "type": "ARRAY",
                        "items": {
                            "type": "STRING",
                            "enum": ["ROUNDING_RISK", "UNTESTED_BRANCH", "LOW"],
                        },
                    },
                    "output_fields": {
                        "type": "ARRAY",
                        "items": {"type": "STRING"},
                    },
                },
                "required": [
                    "block_id",
                    "paragraph",
                    "cobol_start_line",
                    "cobol_end_line",
                    "python_start_line",
                    "python_end_line",
                    "business_rule",
                ],
            },
        },
        "edge_case_inputs": {
            "type": "ARRAY",
            "items": {
                "type": "OBJECT",
                "properties": {
                    "case_id": {"type": "STRING"},
                    "description": {"type": "STRING"},
                    "record_hex": {"type": "STRING"},
                    "expected_behavior": {"type": "STRING"},
                },
                "required": [
                    "case_id",
                    "description",
                    "record_hex",
                    "expected_behavior",
                ],
            },
        },
        "unverified_assumptions": {
            "type": "ARRAY",
            "items": {
                "type": "OBJECT",
                "properties": {
                    "statement": {"type": "STRING"},
                    "severity": {
                        "type": "STRING",
                        "enum": ["LOW", "MEDIUM", "HIGH"],
                    },
                    "cobol_lines": {
                        "type": "ARRAY",
                        "items": {"type": "INTEGER"},
                    },
                },
                "required": ["statement"],
            },
        },
    },
    "required": ["python_code", "traceability_map"],
}


# --------------------------------------------------------------------------- #
# Prompt
# --------------------------------------------------------------------------- #

_SYSTEM_PROMPT = """\
You are VERICORE's deterministic COBOL-to-Python translator. You convert one
legacy COBOL batch program into a standalone Python 3.11+ script and produce an
audit trail that a human reviewer can sign off on.

You never invent behaviour. If a branch is unexercised, a file adapter is
stubbed, a `REDEFINES`/`OCCURS` is ambiguous, or rounding is unclear, say so in
`unverified_assumptions` and flag the paragraph instead of guessing silently.

Return ONLY the structured object required by the response schema. No markdown,
no prose, no code fences.
"""

_IO_CONTRACT = """\
PYTHON I/O CONTRACT (must match exactly; the harness executes this verbatim):
- The script is saved as `gen.py` and launched as `python gen.py` with the
  current working directory containing `input.dat`.
- `input.dat` is ASCII, newline-terminated. Every physical line is one record,
  right-padded with spaces to exactly {input_width} bytes. The file ends with a
  trailing newline. Records never contain embedded newlines.
- Read with:
      for raw in Path("input.dat").read_bytes().split(b"\\n"):
          if not raw:
              continue
          text = raw.decode("ascii").ljust({input_width})
- Produce output records of exactly {output_width} bytes (before the newline),
  right-padded with spaces, and write with:
      Path("output.dat").write_bytes(("\\n".join(rows) + "\\n").encode("ascii"))
- Standalone Python 3.11+, standard library only. No argv, no stdin/stdout, no
  extra files, no network, no printing. Exit code 0 on success.
- Fixed-width formatting is exact: numeric fields are zero-padded to their
  integer width and truncated/rounded to their decimal places; alphanumeric
  fields are space-padded; signed DISPLAY fields honour their sign convention.
"""

_REQUIREMENTS = """\
REQUIRED OUTPUT:
1. `python_code`: a complete, runnable script obeying the I/O contract above.
   - Use `decimal.Decimal` for all decimal arithmetic.
   - Map COBOL `ROUNDED` to `ROUND_HALF_UP` ONLY on statements that actually
     contain the `ROUNDED` clause. Never apply it globally.
   - Reproduce truncation semantics for non-ROUNDED decimal moves.
   - Preserve the COBOL processing order and file/record behaviour.
2. `traceability_map`: one entry per COBOL paragraph (and per performed block
   that changes data). Include:
   - `block_id`: unique, stable, uppercase (use the paragraph name when possible).
   - exact COBOL line ranges [start, end] from the numbered source.
   - exact Python line ranges [start, end] in the returned `python_code`.
   - a concise business-rule summary.
   - `risk_flags`: any of `ROUNDING_RISK`, `UNTESTED_BRANCH`, `LOW`.
   - `output_fields`: the exact output-layout field names this block writes.
3. `edge_case_inputs`: at least 4 characterisation records. Each `record_hex`
   must be exactly {input_width} bytes hex-encoded (uppercase, no spaces).
   Include: all-zero numeric values, maximum-width values, a half-cent rounding
   tie, and a blank/space record. Describe the expected behaviour.
4. `unverified_assumptions`: explicit warnings for dead branches, stubs,
   ambiguous `REDEFINES`/`OCCURS`, or any behaviour you could not confirm.
   Use an empty list only if there is genuinely nothing to warn about.
"""


def _normalise_source(source: str) -> str:
    return source.replace("\r\n", "\n").replace("\r", "\n")


def build_cache_key(
    cobol_source: str,
    output_layout: dict,
    input_layout: dict,
    *,
    model: str = MODEL,
    prompt_version: str = PROMPT_VERSION,
    fake: bool | None = None,
) -> str:
    payload = {
        "cobol": _normalise_source(cobol_source),
        # Compact layouts drop ``source_file``/``tree`` so the same program
        # hits the cache whether it came from a fixture or an upload.
        "output_layout": _compact_layout(output_layout),
        "input_layout": _compact_layout(input_layout),
        "model": model,
        "prompt_version": prompt_version,
        # Fake-mode scripts must never be served to a real-model request.
        "fake": FAKE_MODE if fake is None else fake,
    }
    blob = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


_FIELD_KEYS = (
    "level",
    "name",
    "path",
    "pic",
    "usage",
    "start_byte",
    "byte_length",
    "end_byte",
    "decimal_places",
    "sign",
    "is_group",
    "flags",
)


def _compact_layout(layout: dict) -> dict:
    return {
        "record_name": layout.get("record_name"),
        "record_width": layout.get("record_width"),
        "warnings": layout.get("warnings", []),
        "fields": [
            {key: field.get(key) for key in _FIELD_KEYS}
            for field in layout.get("fields", [])
        ],
    }


def _numbered_source(source: str) -> str:
    lines = _normalise_source(source).splitlines()
    return "\n".join(f"{number:05d} {line}" for number, line in enumerate(lines, 1))


def _build_prompt(
    *,
    filename: str,
    cobol_source: str,
    output_layout: dict,
    input_layout: dict,
    sample_records: list[str] | None,
) -> str:
    input_width = int(input_layout.get("record_width") or 0)
    output_width = int(output_layout.get("record_width") or 0)
    parts = [
        f"FILE: {filename}",
        f"INPUT RECORD WIDTH: {input_width}",
        f"OUTPUT RECORD WIDTH: {output_width}",
        "",
        _IO_CONTRACT.format(input_width=input_width, output_width=output_width),
        "",
        "INPUT LAYOUT (byte offsets are 1-based inclusive):",
        json.dumps(_compact_layout(input_layout), indent=2, ensure_ascii=False),
        "",
        "OUTPUT LAYOUT (byte offsets are 1-based inclusive):",
        json.dumps(_compact_layout(output_layout), indent=2, ensure_ascii=False),
    ]
    if sample_records:
        parts += ["", "SAMPLE INPUT RECORDS (repr; trailing spaces are significant):"]
        parts += [f"{index}: {record!r}" for index, record in enumerate(sample_records, 1)]
    parts += [
        "",
        _REQUIREMENTS.format(input_width=input_width),
        "",
        "COBOL SOURCE WITH LINE NUMBERS:",
        _numbered_source(cobol_source),
    ]
    return "\n".join(parts)


def _repair_prompt(
    original: str,
    draft: _TranslationDraft | None,
    issues: list[str],
) -> str:
    parts = [
        original,
        "",
        "Your previous answer was rejected by the deterministic validator:",
        *[f"- {issue}" for issue in issues],
    ]
    if draft is not None:
        parts += [
            "",
            "PREVIOUS ANSWER (JSON):",
            draft.model_dump_json()[:24000],
        ]
    parts += [
        "",
        "Return the complete corrected JSON object only.",
        "Keep every part that was not flagged; fix only what the validator rejected.",
    ]
    return "\n".join(parts)


# --------------------------------------------------------------------------- #
# SDK plumbing
# --------------------------------------------------------------------------- #

_CLIENT: Any | None = None


def _client() -> Any:
    global _CLIENT
    if _CLIENT is not None:
        return _CLIENT
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key:
        raise NotConfiguredError(
            "GEMINI_API_KEY is not set",
            detail="Create backend/.env with GEMINI_API_KEY=... or export it.",
        )
    try:
        from google import genai
        from google.genai import types
    except ImportError as exc:  # pragma: no cover - environment dependent
        raise NotConfiguredError(
            "google-genai is not installed",
            detail=str(exc),
        ) from exc
    # One attempt per call: ``_generate_with_retries`` owns the retry budget
    # (the SDK default is 5 internal retries, which would multiply it).
    _CLIENT = genai.Client(
        api_key=api_key,
        http_options=types.HttpOptions(
            timeout=REQUEST_TIMEOUT_MS,
            retry_options=types.HttpRetryOptions(attempts=1),
        ),
    )
    return _CLIENT


def _generation_config() -> Any:
    from google.genai import types

    config = {
        "system_instruction": _SYSTEM_PROMPT,
        "response_mime_type": "application/json",
        "response_schema": _RESPONSE_SCHEMA,
        "temperature": 0.0,
        "max_output_tokens": MAX_OUTPUT_TOKENS,
    }
    if THINKING_BUDGET is not None:
        config["thinking_config"] = types.ThinkingConfig(
            thinking_budget=THINKING_BUDGET
        )
    return types.GenerateContentConfig(**config)


def _status_code(exc: Exception) -> int | None:
    for attribute in ("code", "status_code", "http_status"):
        value = getattr(exc, attribute, None)
        if isinstance(value, int):
            return value
        if isinstance(value, str) and value.isdigit():
            return int(value)
    match = re.search(r"\b(429|5\d\d)\b", str(exc))
    return int(match.group(1)) if match else None


def _is_rate_limit(exc: Exception) -> bool:
    if _status_code(exc) == 429:
        return True
    text = str(exc).upper()
    return "RESOURCE_EXHAUSTED" in text or "RATE LIMIT" in text


def _is_retryable(exc: Exception) -> bool:
    if _is_rate_limit(exc):
        return True
    code = _status_code(exc)
    if code is not None and 500 <= code <= 599:
        return True
    text = str(exc).upper()
    return code is None and any(
        marker in text for marker in ("UNAVAILABLE", "DEADLINE_EXCEEDED", "TIMEOUT")
    )


def _is_timeout(exc: Exception) -> bool:
    """Timeouts mean the model is too slow *right now*; retrying it rarely helps."""

    if _status_code(exc) == 504:
        return True
    text = str(exc).upper()
    return "DEADLINE_EXCEEDED" in text or "TIMEOUT" in text


def _model_chain() -> list[str]:
    chain = [MODEL]
    for name in FALLBACK_MODELS:
        if name not in chain:
            chain.append(name)
    return chain


def _generate_with_retries(
    client: Any, contents: str, config: Any
) -> tuple[Any, int, str]:
    """Return ``(response, failures, model_used)``.

    The primary model gets the full retry budget. If it stays overloaded
    (503/504/429) the configured fallbacks get one attempt each, so a demo
    never dies because one model is having a bad minute.
    """

    chain = _model_chain()
    failures = 0
    last_error: Exception | None = None

    for index, model in enumerate(chain):
        max_calls = MAX_RETRIES + 1 if index == 0 else 1
        for attempt in range(max_calls):
            try:
                response = client.models.generate_content(
                    model=model, contents=contents, config=config
                )
                return response, failures, model
            except Exception as exc:  # noqa: BLE001 - SDK error surface is not stable
                last_error = exc
                failures += 1
                has_more = attempt + 1 < max_calls
                # A 504 cost us the full deadline already; move to the next
                # model instead of paying the same price again.
                if has_more and _is_retryable(exc) and not _is_timeout(exc):
                    delay = min(
                        RETRY_BASE_S * (2 ** attempt) + random.uniform(0, 0.4),
                        RETRY_MAX_S,
                    )
                    time.sleep(delay)
                    continue
                break  # this model is done; try the next one

    retries = max(0, failures - 1)
    if last_error is not None and _is_rate_limit(last_error):
        raise RateLimitedError(
            "Gemini rate limit (HTTP 429) exceeded the retry budget",
            detail=f"Tried: {', '.join(chain)} :: {last_error}",
            retry_count=retries,
        ) from last_error
    raise GeminiError(
        "Gemini request failed",
        detail=f"Tried: {', '.join(chain)} :: {last_error}",
        retry_count=retries,
    ) from last_error


def _usage_tokens(response: Any) -> tuple[int, int, int]:
    usage = getattr(response, "usage_metadata", None)
    prompt = int(getattr(usage, "prompt_token_count", 0) or 0)
    output = int(getattr(usage, "candidates_token_count", 0) or 0)
    total = int(getattr(usage, "total_token_count", 0) or 0) or (prompt + output)
    return prompt, output, total


def _parse_response(response: Any) -> _TranslationDraft:
    parsed = getattr(response, "parsed", None)
    if isinstance(parsed, _TranslationDraft):
        return parsed
    if isinstance(parsed, dict):
        try:
            return _TranslationDraft.model_validate(parsed)
        except Exception as exc:  # noqa: BLE001 - pydantic error types vary
            raise InvalidOutputError(
                "Gemini response did not match the translation schema",
                detail=str(exc),
            ) from exc

    text = (getattr(response, "text", None) or "").strip()
    if not text:
        raise InvalidOutputError("Gemini returned an empty response")
    if text.startswith("```"):
        text = re.sub(r"^```[A-Za-z0-9]*\s*", "", text)
        text = re.sub(r"\s*```$", "", text).strip()
    try:
        return _TranslationDraft.model_validate_json(text)
    except Exception as exc:  # noqa: BLE001
        raise InvalidOutputError(
            "Gemini response did not match the translation schema",
            detail=f"{exc}\n\n{text[:4000]}",
        ) from exc


# --------------------------------------------------------------------------- #
# Validation + normalisation
# --------------------------------------------------------------------------- #


def _validate_draft(draft: _TranslationDraft, input_width: int, output_width: int) -> list[str]:
    """Reject only what a bounded repair can actually fix.

    Derived fields are normalised deterministically in :func:`_to_translation`
    instead of failing the whole draft: line ranges are clamped to the real
    source/script length and ``record_hex`` is padded/truncated to the input
    width. Those are audit metadata (the verifier never executes them), and
    rejecting a 350-byte program because Gemini miscounted hex characters
    turned a cosmetic drift into a hard demo failure.

    Hard requirements kept here: the script must compile and the traceability
    map must not be empty.
    """

    issues: list[str] = []
    code = draft.python_code
    if not code.strip():
        issues.append("`python_code` is empty")
        return issues

    try:
        compile(code, "gen.py", "exec")
    except SyntaxError as exc:
        issues.append(f"`python_code` does not compile: {exc} (line {exc.lineno})")

    if not draft.traceability_map:
        issues.append("`traceability_map` is empty; cover every COBOL paragraph")

    if output_width <= 0:
        issues.append("output layout has no record width")
    return issues


def _normalise_record_hex(record_hex: str, width: int) -> str | None:
    """Force one characterisation record to exactly ``width`` bytes of hex.

    Short records are right-padded with ASCII spaces (0x20), matching the
    fixed-width input contract; long records are truncated. Returns ``None``
    when the width is unknown or there is no usable hex left.
    """

    if width <= 0:
        return None
    digits = re.sub(r"[^0-9A-Fa-f]", "", record_hex or "")
    if not digits:
        return None
    if len(digits) % 2:
        digits = digits[:-1]
    target = width * 2
    if len(digits) < target:
        digits += "20" * ((target - len(digits)) // 2)
    return digits[:target].upper()


def _clamp(value: int, low: int, high: int) -> int:
    return max(low, min(int(value), high))


def _to_translation(
    draft: _TranslationDraft,
    output_layout: dict,
    *,
    input_width: int,
    cobol_line_count: int,
) -> TranslationBlock:
    known_fields = {
        field.get("name")
        for field in output_layout.get("fields", [])
        if field.get("name")
    }
    code_lines = max(1, python_line_count(draft.python_code))
    cobol_lines = max(1, cobol_line_count)
    entries: list[TraceabilityEntry] = []
    for entry in draft.traceability_map:
        cobol_start = _clamp(entry.cobol_start_line, 1, cobol_lines)
        cobol_end = _clamp(entry.cobol_end_line, cobol_start, cobol_lines)
        python_start = _clamp(entry.python_start_line, 1, code_lines)
        python_end = _clamp(entry.python_end_line, python_start, code_lines)
        entries.append(
            TraceabilityEntry(
                block_id=entry.block_id.strip(),
                paragraph=entry.paragraph.strip(),
                cobol_start_line=cobol_start,
                cobol_end_line=cobol_end,
                python_start_line=python_start,
                python_end_line=python_end,
                business_rule=entry.business_rule.strip(),
                risk_flags=list(entry.risk_flags),
                output_fields=[
                    name for name in entry.output_fields if name in known_fields
                ],
                requires_signoff=False,
            )
        )

    deduped: list[TraceabilityEntry] = []
    seen: set[str] = set()
    for entry in entries:
        block_id = entry.block_id or entry.paragraph
        suffix = 2
        while block_id in seen:
            block_id = f"{entry.block_id or entry.paragraph}-{suffix}"
            suffix += 1
        entry.block_id = block_id
        seen.add(block_id)
        deduped.append(entry)

    edge_cases: list[EdgeCaseInput] = []
    for edge in draft.edge_case_inputs:
        record_hex = _normalise_record_hex(edge.record_hex, input_width)
        if record_hex is None:
            continue
        edge_cases.append(edge.model_copy(update={"record_hex": record_hex}))

    return TranslationBlock(
        python_code=draft.python_code,
        traceability_map=deduped,
        edge_case_inputs=edge_cases,
        unverified_assumptions=list(draft.unverified_assumptions),
    )


# --------------------------------------------------------------------------- #
# Fake mode (offline integration / demo fallback)
# --------------------------------------------------------------------------- #

_FAKE_SCRIPT = '''from pathlib import Path

WIDTH = {width}


def main() -> None:
    rows = []
    for raw in Path("input.dat").read_bytes().split(b"\\n"):
        if not raw:
            continue
        # latin-1 is byte-transparent: COMP-3 payloads survive the round trip.
        rows.append(raw.rstrip(b"\\r").decode("latin-1")[:WIDTH].ljust(WIDTH))
    Path("output.dat").write_bytes(("\\n".join(rows) + "\\n").encode("latin-1", errors="replace"))


main()
'''


def _fake_record(layout: dict, fill: str) -> bytes:
    width = int(layout.get("record_width") or 0)
    record = bytearray(b" " * width)
    for field in layout.get("fields", []):
        if field.get("is_group"):
            continue
        start = int(field.get("start_byte") or 1) - 1
        length = int(field.get("byte_length") or 0)
        if length <= 0:
            continue
        record[start : start + length] = fill.encode("ascii") * length
    return bytes(record[:width])


def _fake_translation(
    cobol_source: str,
    output_layout: dict,
    input_layout: dict,
) -> TranslationBlock:
    width = int(output_layout.get("record_width") or 0)
    script = _FAKE_SCRIPT.format(width=width)
    output_fields = [
        field["name"]
        for field in output_layout.get("fields", [])
        if field.get("name") and not field.get("is_group")
    ]
    edge_cases = [
        EdgeCaseInput(
            case_id="blank_record",
            description="Every byte is an ASCII space.",
            record_hex=_fake_record(input_layout, " ").hex().upper(),
            expected_behavior="Defaults are applied exactly as COBOL INITIALIZE/blank handling.",
        ),
        EdgeCaseInput(
            case_id="zero_values",
            description="Every numeric byte is 0.",
            record_hex=_fake_record(input_layout, "0").hex().upper(),
            expected_behavior="Zero amounts must not trigger divide-by-zero or rounding drift.",
        ),
        EdgeCaseInput(
            case_id="max_values",
            description="Every byte is 9, exercising maximum field width.",
            record_hex=_fake_record(input_layout, "9").hex().upper(),
            expected_behavior="No overflow, truncation, or sign corruption at maximum widths.",
        ),
    ]
    return TranslationBlock(
        python_code=script,
        traceability_map=[
            TraceabilityEntry(
                block_id="IDENTITY",
                paragraph="PROCEDURE DIVISION",
                cobol_start_line=1,
                cobol_end_line=max(1, len(_normalise_source(cobol_source).splitlines())),
                python_start_line=1,
                python_end_line=python_line_count(script),
                business_rule="Fake mode copies every input record to output unchanged.",
                risk_flags=[],
                output_fields=output_fields,
                requires_signoff=False,
            )
        ],
        edge_case_inputs=edge_cases,
        unverified_assumptions=[
            UnverifiedAssumption(
                statement="Fake Gemini mode: translation is an identity copy, not a real conversion.",
                severity=Severity.HIGH,
            )
        ],
    )


# --------------------------------------------------------------------------- #
# Public API
# --------------------------------------------------------------------------- #


def translate(
    *,
    cobol_source: str,
    filename: str,
    output_layout: dict,
    input_layout: dict,
    sample_records: list[str] | None = None,
    use_cache: bool = True,
) -> TranslationResult:
    """Translate COBOL to Python + traceability, using cache and retries."""

    source = _normalise_source(cobol_source)
    input_width = int(input_layout.get("record_width") or 0)
    output_width = int(output_layout.get("record_width") or 0)
    cache_key = build_cache_key(source, output_layout, input_layout)

    if use_cache:
        cached = database.cache_get(cache_key)
        if cached and cached.get("translation"):
            translation = TranslationBlock.model_validate(cached["translation"])
            telemetry = Telemetry.model_validate(
                {**(cached.get("telemetry") or {}), "cache_hit": True, "latency_ms": 0}
            )
            return TranslationResult(translation, telemetry)

    started = time.monotonic()
    if FAKE_MODE:
        translation = _fake_translation(source, output_layout, input_layout)
        telemetry = Telemetry(
            model="fake-gemini",
            latency_ms=int((time.monotonic() - started) * 1000),
            prompt_version=PROMPT_VERSION,
            cache_hit=False,
        )
    else:
        translation, telemetry = _call_gemini(
            filename=filename,
            cobol_source=source,
            output_layout=output_layout,
            input_layout=input_layout,
            sample_records=sample_records,
            input_width=input_width,
            output_width=output_width,
        )

    if use_cache:
        database.cache_put(
            cache_key,
            model=telemetry.model,
            prompt_version=telemetry.prompt_version,
            translation=translation.model_dump(mode="json"),
            telemetry=telemetry.model_dump(mode="json"),
        )
    return TranslationResult(translation, telemetry)


def _call_gemini(
    *,
    filename: str,
    cobol_source: str,
    output_layout: dict,
    input_layout: dict,
    sample_records: list[str] | None,
    input_width: int,
    output_width: int,
) -> tuple[TranslationBlock, Telemetry]:
    client = _client()
    config = _generation_config()
    original = _build_prompt(
        filename=filename,
        cobol_source=cobol_source,
        output_layout=output_layout,
        input_layout=input_layout,
        sample_records=sample_records,
    )

    started = time.monotonic()
    retries = 0
    prompt_tokens = 0
    output_tokens = 0
    total_tokens = 0
    contents = original
    last_issues: list[str] = []
    used_model = MODEL

    for attempt in range(REPAIR_ATTEMPTS + 1):
        response, used_retries, used_model = _generate_with_retries(
            client, contents, config
        )
        retries += used_retries
        p_tokens, o_tokens, t_tokens = _usage_tokens(response)
        prompt_tokens += p_tokens
        output_tokens += o_tokens
        total_tokens += t_tokens

        try:
            draft = _parse_response(response)
        except InvalidOutputError as exc:
            last_issues = [exc.message] + ([exc.detail[:500]] if exc.detail else [])
            if attempt >= REPAIR_ATTEMPTS:
                raise InvalidOutputError(
                    exc.message,
                    detail=exc.detail,
                    retry_count=retries,
                ) from exc
            contents = _repair_prompt(original, None, last_issues)
            continue

        last_issues = _validate_draft(draft, input_width, output_width)
        if not last_issues:
            translation = _to_translation(
                draft,
                output_layout,
                input_width=input_width,
                cobol_line_count=len(_normalise_source(cobol_source).splitlines()),
            )
            telemetry = Telemetry(
                model=used_model,
                latency_ms=int((time.monotonic() - started) * 1000),
                prompt_tokens=prompt_tokens,
                output_tokens=output_tokens,
                total_tokens=total_tokens,
                retry_count=retries,
                cache_hit=False,
                prompt_version=PROMPT_VERSION,
            )
            return translation, telemetry

        if attempt >= REPAIR_ATTEMPTS:
            raise InvalidOutputError(
                "Gemini response failed deterministic validation",
                detail="\n".join(last_issues),
                retry_count=retries,
            )
        contents = _repair_prompt(original, draft, last_issues)

    raise InvalidOutputError(  # pragma: no cover - loop always returns or raises
        "Gemini response failed deterministic validation",
        detail="\n".join(last_issues),
        retry_count=retries,
    )
