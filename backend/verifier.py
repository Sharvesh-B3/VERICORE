"""Zero-AI byte-offset comparator.

Compares the COBOL reference ``output.dat`` against the Python candidate
``output.dat`` record-by-record and byte-by-byte, mapping every differing byte
back to a field via ``layout_parser``.

Records are right-padded to the parsed record width before comparison, because
GnuCOBOL ``LINE SEQUENTIAL`` trims trailing spaces on write.
"""

from __future__ import annotations

import csv
import json
from pathlib import Path

from .layout_parser import Field, Layout, field_at

STATUS_OK = "OK"
STATUS_BYTE_DRIFT = "BYTE_DRIFT"
STATUS_LENGTH_SHIFT = "LENGTH_SHIFT"

KIND_VALUE_MISMATCH = "VALUE_MISMATCH"
KIND_MISSING_RECORD = "MISSING_RECORD"
KIND_EXTRA_RECORD = "EXTRA_RECORD"
KIND_LENGTH_SHIFT = "LENGTH_SHIFT"

_PACKED_USAGES = {"COMP-3", "COMPUTATIONAL-3", "PACKED-DECIMAL"}
_POS_OVERPUNCH = dict(zip("{ABCDEFGHI", "0123456789"))
_NEG_OVERPUNCH = dict(zip("}JKLMNOPQR", "0123456789"))

_CSV_FIELDS = [
    "record_index",
    "kind",
    "byte_start",
    "byte_end",
    "byte_length",
    "field_name",
    "field_path",
    "expected_raw",
    "actual_raw",
    "expected_value",
    "actual_value",
]


# --------------------------------------------------------------------------- #
# Reading + normalising
# --------------------------------------------------------------------------- #


def _read_records(path: Path, width: int) -> list[bytes]:
    data = path.read_bytes()
    if b"\n" in data:
        lines = data.split(b"\n")
        if lines and lines[-1] == b"":
            lines.pop()
        return [line.rstrip(b"\r") for line in lines]
    if width <= 0:
        return [data]
    return [data[i : i + width] for i in range(0, len(data), width)]


def _normalise(record: bytes, width: int) -> bytes:
    if len(record) < width:
        return record.ljust(width, b" ")
    return record


# --------------------------------------------------------------------------- #
# Value decoding for display
# --------------------------------------------------------------------------- #


def _is_numeric(field: Field) -> bool:
    if not field.pic:
        return False
    return not any(ch in "XA" for ch in field.pic.upper())


def _format_scaled(number: int, decimals: int, negative: bool) -> str:
    if decimals > 0:
        digits = str(number).rjust(decimals + 1, "0")
        body = f"{digits[:-decimals]}.{digits[-decimals:]}"
    else:
        body = str(number)
    return ("-" if negative and number != 0 else "") + body


def _decode_display(raw: bytes, field: Field) -> str | None:
    text = raw.decode("latin-1")
    negative = False
    if field.sign and text:
        first = text[0]
        if first in "+-":
            negative = first == "-"
            text = text[1:]
        else:
            last = text[-1]
            if last in _NEG_OVERPUNCH:
                negative = True
                text = text[:-1] + _NEG_OVERPUNCH[last]
            elif last in _POS_OVERPUNCH:
                text = text[:-1] + _POS_OVERPUNCH[last]
    cleaned = text.replace(" ", "")
    if not cleaned or not cleaned.isdigit():
        return None
    return _format_scaled(int(cleaned), field.decimal_places, negative)


def _decode_packed(raw: bytes, field: Field) -> str | None:
    nibbles: list[int] = []
    for byte in raw:
        nibbles.append(byte >> 4)
        nibbles.append(byte & 0x0F)
    if not nibbles:
        return None
    sign_nibble = nibbles[-1]
    digits = nibbles[:-1]
    if any(d > 9 for d in digits):
        return None
    number = int("".join(str(d) for d in digits) or "0")
    return _format_scaled(number, field.decimal_places, sign_nibble == 0x0D)


def _decode(raw: bytes, field: Field | None) -> str | None:
    if field is None or not _is_numeric(field):
        return None
    if field.usage.upper() in _PACKED_USAGES:
        return _decode_packed(raw, field)
    return _decode_display(raw, field)


# --------------------------------------------------------------------------- #
# Diff construction
# --------------------------------------------------------------------------- #


def _record_diff(
    record_index: int,
    kind: str,
    byte_start: int,
    byte_length: int,
    field: Field | None,
    expected: bytes | None,
    actual: bytes | None,
) -> dict:
    return {
        "record_index": record_index,
        "kind": kind,
        "byte_start": byte_start,
        "byte_length": byte_length,
        "byte_end": byte_start + byte_length - 1,
        "field_name": field.name if field else None,
        "field_path": field.path if field else None,
        "expected_raw": expected.decode("latin-1") if expected is not None else None,
        "actual_raw": actual.decode("latin-1") if actual is not None else None,
        "expected_value": _decode(expected, field) if expected is not None else None,
        "actual_value": _decode(actual, field) if actual is not None else None,
    }


def _compare_record(
    record_index: int,
    reference: bytes,
    candidate: bytes,
    width: int,
    offset_field: dict[int, Field | None],
) -> list[dict]:
    diffs: list[dict] = []
    covered: set[int] = set()
    index = 0
    while index < width:
        if reference[index] == candidate[index] or index in covered:
            index += 1
            continue

        field = offset_field.get(index + 1)
        if field is not None:
            start = field.start_byte - 1
            end = min(field.end_byte, width)
        else:
            start = index
            end = index + 1
            while (
                end < width
                and reference[end] != candidate[end]
                and offset_field.get(end + 1) is None
            ):
                end += 1

        covered.update(range(start, end))
        diffs.append(
            _record_diff(
                record_index,
                KIND_VALUE_MISMATCH,
                start + 1,
                end - start,
                field,
                reference[start:end],
                candidate[start:end],
            )
        )
        index = end
    return diffs


# --------------------------------------------------------------------------- #
# Public API
# --------------------------------------------------------------------------- #


def compare(
    reference_output: str | Path,
    candidate_output: str | Path,
    layout: Layout,
    *,
    max_diffs: int = 1000,
    artifacts_dir: str | Path | None = None,
) -> dict:
    """Return the frozen ``verification`` block for two output files."""
    reference_output = Path(reference_output)
    candidate_output = Path(candidate_output)
    width = layout.record_width

    reference_records = _read_records(reference_output, width)
    candidate_records = _read_records(candidate_output, width)

    normalised_reference = [_normalise(r, width) for r in reference_records]
    normalised_candidate = [_normalise(r, width) for r in candidate_records]

    offset_field = {offset: field_at(layout, offset) for offset in range(1, width + 1)}

    diffs: list[dict] = []
    counts = {
        "value_mismatch": 0,
        "missing": 0,
        "extra": 0,
        "length_shift": 0,
    }

    for index, (ref, cand) in enumerate(zip(normalised_reference, normalised_candidate)):
        raw_ref = reference_records[index]
        raw_cand = candidate_records[index]
        for raw in (raw_ref, raw_cand):
            if len(raw) > width:
                counts["length_shift"] += 1
                diffs.append(
                    _record_diff(
                        index + 1,
                        KIND_LENGTH_SHIFT,
                        1,
                        len(raw),
                        None,
                        raw_ref,
                        raw_cand,
                    )
                )
                break
        if len(raw_ref) > width or len(raw_cand) > width:
            continue

        record_diffs = _compare_record(index + 1, ref, cand, width, offset_field)
        for diff in record_diffs:
            counts["value_mismatch"] += 1
        diffs.extend(record_diffs)

    if len(normalised_reference) > len(normalised_candidate):
        counts["missing"] = len(normalised_reference) - len(normalised_candidate)
        for index in range(len(candidate_records), len(reference_records)):
            diffs.append(
                _record_diff(
                    index + 1,
                    KIND_MISSING_RECORD,
                    1,
                    width,
                    None,
                    reference_records[index],
                    None,
                )
            )
    elif len(normalised_candidate) > len(normalised_reference):
        counts["extra"] = len(normalised_candidate) - len(normalised_reference)
        for index in range(len(reference_records), len(candidate_records)):
            diffs.append(
                _record_diff(
                    index + 1,
                    KIND_EXTRA_RECORD,
                    1,
                    width,
                    None,
                    None,
                    candidate_records[index],
                )
            )

    pairs = list(zip(normalised_reference, normalised_candidate))
    matching_records = sum(1 for ref, cand in pairs if ref == cand)
    record_denominator = max(len(normalised_reference), len(normalised_candidate)) or 1
    record_parity = round(matching_records / record_denominator * 100, 2)

    leaf_fields = [
        field
        for field in layout.leaves()
        if field.byte_length > 0 and field.start_byte >= 1 and field.end_byte <= width
    ]
    total_fields = len(pairs) * len(leaf_fields)
    matched_fields = 0
    for ref, cand in pairs:
        for field in leaf_fields:
            if ref[field.start_byte - 1 : field.end_byte] == cand[field.start_byte - 1 : field.end_byte]:
                matched_fields += 1
    field_parity = round(matched_fields / total_fields * 100, 2) if total_fields else 100.0

    truncated = len(diffs) > max_diffs
    emitted = diffs[:max_diffs]

    if counts["missing"] or counts["extra"] or counts["length_shift"]:
        status = STATUS_LENGTH_SHIFT
    elif counts["value_mismatch"]:
        status = STATUS_BYTE_DRIFT
    else:
        status = STATUS_OK

    first = emitted[0] if emitted else None

    if artifacts_dir is None:
        artifacts_dir = candidate_output.parent.parent / "artifacts"
    artifacts_dir = Path(artifacts_dir)
    artifacts_dir.mkdir(parents=True, exist_ok=True)
    diff_json = artifacts_dir / "diff.json"
    diff_csv = artifacts_dir / "diff.csv"

    block = {
        "status": status,
        "record_parity_pct": record_parity,
        "field_parity_pct": field_parity,
        "records_expected": len(reference_records),
        "records_actual": len(candidate_records),
        "diff_counts": counts,
        "first_divergence": (
            {
                "record_index": first["record_index"],
                "byte_start": first["byte_start"],
                "field_name": first["field_name"],
            }
            if first
            else None
        ),
        "truncated": truncated,
        "diffs": emitted,
        "artifacts": {
            "cobol_output": str(reference_output),
            "python_output": str(candidate_output),
            "diff_json": str(diff_json),
            "diff_csv": str(diff_csv),
        },
    }

    diff_json.write_text(json.dumps(block, indent=2), encoding="utf-8")
    with diff_csv.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=_CSV_FIELDS)
        writer.writeheader()
        for diff in emitted:
            writer.writerow({key: diff.get(key) for key in _CSV_FIELDS})

    return block
