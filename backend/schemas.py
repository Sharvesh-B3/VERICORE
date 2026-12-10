"""Pydantic contract for VERICORE's REST layer.

Frozen fragments (``layout``, ``verification``, ``reference``, ``candidate``,
``errors``) mirror Person 2's ``CONTRACT.md`` byte-for-byte. The ``translation``,
``telemetry`` and ``review`` blocks are Person 1's additions and are the source
of truth for the frontend mock.

Conventions
-----------
* Byte offsets are 1-based inclusive (``end_byte = start_byte + byte_length - 1``).
* Line ranges are 1-based inclusive and refer to the generated ``python_code``
  or the original COBOL source respectively.
* Contract models allow unknown keys (``extra="allow"``) so that upstream
  additions never break serialization at the REST boundary.
"""

from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, computed_field, field_validator, model_validator


class ContractModel(BaseModel):
    """Base model for wire-format objects coming from teammates' modules."""

    model_config = ConfigDict(extra="allow", populate_by_name=True)


# --------------------------------------------------------------------------- #
# Frozen taxonomy
# --------------------------------------------------------------------------- #


class JobStatus(str, Enum):
    PENDING = "PENDING"
    OK = "OK"
    BYTE_DRIFT = "BYTE_DRIFT"
    LENGTH_SHIFT = "LENGTH_SHIFT"
    INPUT_INVALID = "INPUT_INVALID"
    COBOL_COMPILE_ERROR = "COBOL_COMPILE_ERROR"
    COBOL_RUNTIME_ERROR = "COBOL_RUNTIME_ERROR"
    PYTHON_RUNTIME_ERROR = "PYTHON_RUNTIME_ERROR"
    TIMEOUT = "TIMEOUT"
    OUTPUT_MISSING = "OUTPUT_MISSING"
    # Person 1 additions (never emitted by the deterministic pipeline)
    GEMINI_ERROR = "GEMINI_ERROR"
    GEMINI_RATE_LIMITED = "GEMINI_RATE_LIMITED"
    GEMINI_INVALID_OUTPUT = "GEMINI_INVALID_OUTPUT"
    FAILED = "FAILED"


class RiskFlag(str, Enum):
    ROUNDING_RISK = "ROUNDING_RISK"
    UNTESTED_BRANCH = "UNTESTED_BRANCH"
    LOW = "LOW"


class Severity(str, Enum):
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"


class Decision(str, Enum):
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"


class VersionSource(str, Enum):
    GEMINI = "gemini"
    HUMAN = "human"


# --------------------------------------------------------------------------- #
# Layout (Person 2 contract)
# --------------------------------------------------------------------------- #


class LayoutField(ContractModel):
    level: int
    name: str
    path: str
    pic: str | None = None
    usage: str = "DISPLAY"
    start_byte: int
    byte_length: int
    end_byte: int
    decimal_places: int = 0
    sign: bool = False
    is_group: bool = False
    flags: list[str] = Field(default_factory=list)


class LayoutNode(LayoutField):
    children: list["LayoutNode"] = Field(default_factory=list)


class LayoutBlock(ContractModel):
    record_name: str
    record_width: int
    source_file: str
    warnings: list[str] = Field(default_factory=list)
    fields: list[LayoutField] = Field(default_factory=list)
    tree: LayoutNode | None = None


# --------------------------------------------------------------------------- #
# Verification (Person 2 contract)
# --------------------------------------------------------------------------- #


class DiffCounts(ContractModel):
    value_mismatch: int = 0
    missing: int = 0
    extra: int = 0
    length_shift: int = 0


class DiffEntry(ContractModel):
    record_index: int
    kind: str
    byte_start: int
    byte_length: int
    byte_end: int
    field_name: str | None = None
    field_path: str | None = None
    expected_raw: str | None = None
    actual_raw: str | None = None
    expected_value: str | None = None
    actual_value: str | None = None


class FirstDivergence(ContractModel):
    record_index: int
    byte_start: int
    field_name: str | None = None


class VerificationArtifacts(ContractModel):
    cobol_output: str | None = None
    python_output: str | None = None
    diff_json: str | None = None
    diff_csv: str | None = None


class VerificationBlock(ContractModel):
    status: str
    record_parity_pct: float
    field_parity_pct: float
    records_expected: int
    records_actual: int
    diff_counts: DiffCounts = Field(default_factory=DiffCounts)
    first_divergence: FirstDivergence | None = None
    truncated: bool = False
    diffs: list[DiffEntry] = Field(default_factory=list)
    artifacts: VerificationArtifacts = Field(default_factory=VerificationArtifacts)


class RunBlock(ContractModel):
    stage: str
    ok: bool
    status: str
    exit_code: int | None = None
    stdout: str = ""
    stderr: str = ""
    output_path: str | None = None
    duration_ms: int | None = None
    workdir: str | None = None
    error_line: int | None = None
    cached: bool = False


class ApiError(ContractModel):
    kind: str
    stage: str
    message: str
    detail: str = ""
    line: int | None = None


# --------------------------------------------------------------------------- #
# Translation (Person 1 additions)
# --------------------------------------------------------------------------- #


class TraceabilityEntry(ContractModel):
    block_id: str
    paragraph: str
    cobol_start_line: int
    cobol_end_line: int
    python_start_line: int
    python_end_line: int
    business_rule: str
    risk_flags: list[RiskFlag] = Field(default_factory=list)
    # Output-layout field names this block writes. Used to tie byte-level diff
    # rows to the block that must be signed off.
    output_fields: list[str] = Field(default_factory=list)
    # Computed server-side; never accepted from the model as truth.
    requires_signoff: bool = False


class EdgeCaseInput(ContractModel):
    case_id: str
    description: str
    record_hex: str
    expected_behavior: str

    @field_validator("record_hex")
    @classmethod
    def _normalise_hex(cls, value: str) -> str:
        cleaned = "".join(value.split()).upper()
        if not cleaned or len(cleaned) % 2 != 0:
            raise ValueError("record_hex must be a non-empty, even-length hex string")
        if any(char not in "0123456789ABCDEF" for char in cleaned):
            raise ValueError("record_hex must contain only hex characters")
        return cleaned


class UnverifiedAssumption(ContractModel):
    statement: str
    severity: Severity = Severity.LOW
    cobol_lines: list[int] = Field(default_factory=list)


class TranslationBlock(ContractModel):
    python_code: str
    traceability_map: list[TraceabilityEntry] = Field(default_factory=list)
    edge_case_inputs: list[EdgeCaseInput] = Field(default_factory=list)
    unverified_assumptions: list[UnverifiedAssumption] = Field(default_factory=list)


# --------------------------------------------------------------------------- #
# Telemetry and review
# --------------------------------------------------------------------------- #


class Telemetry(ContractModel):
    model: str
    latency_ms: int = 0
    prompt_tokens: int = 0
    output_tokens: int = 0
    total_tokens: int = 0
    retry_count: int = 0
    cache_hit: bool = False
    prompt_version: str = "v1"

    # The frontend header reads ``tokens`` / ``tokens_in`` / ``tokens_out``.
    # These stay computed so the stored telemetry blob keeps its original keys.
    @computed_field  # type: ignore[prop-decorator]
    @property
    def tokens_in(self) -> int:
        return self.prompt_tokens

    @computed_field  # type: ignore[prop-decorator]
    @property
    def tokens_out(self) -> int:
        return self.output_tokens

    @computed_field  # type: ignore[prop-decorator]
    @property
    def tokens(self) -> int:
        return self.total_tokens or (self.prompt_tokens + self.output_tokens)


class ReviewDecision(ContractModel):
    block_id: str
    decision: Decision
    comment: str | None = None
    reviewer: str = "human"
    decided_at: datetime


class ReviewState(ContractModel):
    blocks: list[ReviewDecision] = Field(default_factory=list)
    pending_block_ids: list[str] = Field(default_factory=list)
    all_resolved: bool = False


# --------------------------------------------------------------------------- #
# Job aggregate
# --------------------------------------------------------------------------- #


class VersionSummary(ContractModel):
    version_no: int
    source: VersionSource
    created_at: datetime


class JobResponse(ContractModel):
    job_id: str
    module_name: str
    sample_id: str | None = None
    created_at: datetime
    updated_at: datetime | None = None
    status: str = JobStatus.PENDING.value
    version_no: int | None = None
    cobol_source: str | None = None
    translation: TranslationBlock | None = None
    telemetry: Telemetry | None = None
    layout: LayoutBlock | None = None
    input_layout: LayoutBlock | None = None
    layout_source: str | None = None
    verification: VerificationBlock | None = None
    reference: RunBlock | None = None
    candidate: RunBlock | None = None
    errors: list[ApiError] = Field(default_factory=list)
    review: ReviewState = Field(default_factory=ReviewState)
    versions: list[VersionSummary] = Field(default_factory=list)


# --------------------------------------------------------------------------- #
# Requests / envelopes
# --------------------------------------------------------------------------- #


class ReverifyRequest(BaseModel):
    python_code: str = Field(min_length=1)


class ReviewRequest(BaseModel):
    block_id: str = Field(min_length=1)
    decision: Decision | None = None
    # ``frontend/src/api.js`` posts ``{block_id, review_status}``; accept both.
    review_status: Decision | None = None
    comment: str | None = None
    reviewer: str = "human"

    @model_validator(mode="after")
    def _coalesce_decision(self) -> "ReviewRequest":
        if self.decision is None:
            if self.review_status is None:
                raise ValueError("either 'decision' or 'review_status' is required")
            self.decision = self.review_status
        return self

    @property
    def resolved_decision(self) -> Decision:
        decision = self.decision or self.review_status
        assert decision is not None  # guaranteed by _coalesce_decision
        return decision


class ReviewResponse(BaseModel):
    job_id: str
    review: ReviewState


class ErrorEnvelope(BaseModel):
    error: ApiError
    job_id: str | None = None


# --------------------------------------------------------------------------- #
# Derived helpers
# --------------------------------------------------------------------------- #


def apply_signoff_requirements(
    translation: TranslationBlock,
    verification: VerificationBlock | None,
) -> list[str]:
    """Recompute ``requires_signoff`` and return the resulting pending ids.

    A block must be signed off when the model flagged a risk **or** when any
    failing diff row targets one of the output fields the block writes.
    """

    failing_fields = {
        diff.field_name
        for diff in (verification.diffs if verification else [])
        if diff.field_name
    }
    required: list[str] = []
    for entry in translation.traceability_map:
        needs_signoff = bool(entry.risk_flags) or bool(
            failing_fields.intersection(entry.output_fields)
        )
        entry.requires_signoff = needs_signoff
        if needs_signoff:
            required.append(entry.block_id)
    return required


def build_review_state(
    translation: TranslationBlock | None,
    decisions: list[ReviewDecision],
) -> ReviewState:
    """Combine stored decisions with the translation's sign-off requirements."""

    if translation is None:
        return ReviewState(blocks=decisions, pending_block_ids=[], all_resolved=True)

    required = [entry.block_id for entry in translation.traceability_map if entry.requires_signoff]
    approved = {
        decision.block_id
        for decision in decisions
        if decision.decision is Decision.APPROVED
    }
    pending = [block_id for block_id in required if block_id not in approved]
    return ReviewState(
        blocks=decisions,
        pending_block_ids=pending,
        all_resolved=not pending,
    )


def python_line_count(python_code: str) -> int:
    return len(python_code.splitlines())


def wire_payload(job: JobResponse) -> dict[str, Any]:
    """Flatten the aggregate into the shape the frontend actually consumes.

    ``frontend/src/sample_response.json`` is flat: ``python_code``,
    ``traceability_map`` and ``untested_branches`` sit at the top level, and
    every traceability block carries a singular ``risk_flag`` plus a
    ``review_status``. The nested ``translation`` block stays internal.
    """

    translation = job.translation
    decisions = {block.block_id: block.decision.value for block in job.review.blocks}

    blocks: list[dict[str, Any]] = []
    untested: list[dict[str, Any]] = []
    for entry in (translation.traceability_map if translation else []):
        flags = [flag.value for flag in entry.risk_flags]
        cobol_lines = [entry.cobol_start_line, entry.cobol_end_line]
        blocks.append(
            {
                "block_id": entry.block_id,
                "cobol_paragraph": entry.paragraph,
                "cobol_lines": cobol_lines,
                "python_lines": [entry.python_start_line, entry.python_end_line],
                "business_rule": entry.business_rule,
                "risk_flag": flags[0] if flags else "NONE",
                "risk_flags": flags,
                "fields": entry.output_fields,
                "output_fields": entry.output_fields,
                "requires_signoff": entry.requires_signoff,
                "review_status": decisions.get(entry.block_id, "PENDING"),
            }
        )
        if RiskFlag.UNTESTED_BRANCH.value in flags:
            untested.append(
                {
                    "cobol_paragraph": entry.paragraph,
                    "cobol_lines": cobol_lines,
                    "reason": entry.business_rule,
                }
            )

    for assumption in (translation.unverified_assumptions if translation else []):
        untested.append(
            {
                "cobol_paragraph": "UNVERIFIED-ASSUMPTION",
                "cobol_lines": assumption.cobol_lines or None,
                "reason": assumption.statement,
                "severity": assumption.severity.value,
            }
        )

    payload = job.model_dump(mode="json", exclude={"translation"})
    payload["python_code"] = translation.python_code if translation else None
    payload["traceability_map"] = blocks
    payload["untested_branches"] = untested
    return payload


LayoutNode.model_rebuild()
