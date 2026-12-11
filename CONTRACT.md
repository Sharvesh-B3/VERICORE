# VERICORE — Frozen Integration Contract

Owner of this contract: **Sharvesh (Person 2)**. Any change requires sign-off from
Aditya, Roshni and Vikas. These shapes are what `backend/layout_parser.py` and
`backend/verifier.py` emit, and what the frontend and REST layer consume.

---

## 1. Byte-offset convention

- `start_byte` is **1-based inclusive** (matches COBOL and "bytes 42-50" UI language).
- `byte_length` is the field width.
- `end_byte = start_byte + byte_length - 1`.
- Internal Python slicing converts to 0-based half-open.
- Invariant (tested): `end_byte == start_byte + byte_length - 1`.

---

## 2. `layout` block

`layout` is the **output** record — the record written to `output.dat`, which is
what the verifier maps diffs against. The pipeline also returns `input_layout`
(the record read from the `.dat`), used only to validate input width; it is
identical to `layout` when a program has a single record layout.

`layout_source` says which record actually supplied `layout`:

- `"output"` — the output FD record (normal case).
- `"input_fallback"` — CardDemo-style programs declare the output FD as a single
  `PIC X(n)` blob and `MOVE` the input record into it. When input and output
  widths match, the pipeline maps diffs through the structured input layout so
  field names are preserved.

```json
{
  "record_name": "TRAN-RECORD",
  "record_width": 350,
  "source_file": "CBTRN02C.cbl",
  "warnings": ["REDEFINES not resized: FILLER at level 5"],
  "fields": [
    {
      "level": 5,
      "name": "TRAN-AMT",
      "path": "TRAN-RECORD.TRAN-AMT",
      "pic": "S9(09)V99",
      "usage": "COMP-3",
      "start_byte": 42,
      "byte_length": 6,
      "end_byte": 47,
      "decimal_places": 2,
      "sign": true,
      "is_group": false,
      "flags": []
    }
  ],
  "tree": { "level": 1, "name": "TRAN-RECORD", "children": [] }
}
```

- `fields` — flat declaration-order list (verifier + UI table use this).
- `tree` — same node shape, nested via `children` (UI viewer uses this).
- `path` — dotted path, disambiguates repeated leaf names.
- `flags` — subset of `REDEFINES`, `OCCURS`, `OCCURS_DEPENDING_ON`,
  `UNSUPPORTED_USAGE`, `EDITED`, `SIGN_SEPARATE`.

---

## 3. `verification` block

```json
{
  "status": "BYTE_DRIFT",
  "record_parity_pct": 98.0,
  "field_parity_pct": 99.71,
  "records_expected": 100,
  "records_actual": 100,
  "diff_counts": { "value_mismatch": 3, "missing": 0, "extra": 0, "length_shift": 0 },
  "first_divergence": { "record_index": 14, "byte_start": 42, "field_name": "TRAN-AMT" },
  "truncated": false,
  "diffs": [
    {
      "record_index": 14,
      "kind": "VALUE_MISMATCH",
      "byte_start": 42,
      "byte_length": 6,
      "byte_end": 47,
      "field_name": "TRAN-AMT",
      "field_path": "TRAN-RECORD.TRAN-AMT",
      "expected_raw": "0012455{",
      "actual_raw": "0012455A",
      "expected_value": "1245.50",
      "actual_value": "1245.51"
    }
  ],
  "artifacts": {
    "cobol_output": "/tmp/vericore_<id>/cobol/output.dat",
    "python_output": "/tmp/vericore_<id>/python/output.dat",
    "diff_json": "/tmp/vericore_<id>/artifacts/diff.json",
    "diff_csv": "/tmp/vericore_<id>/artifacts/diff.csv"
  }
}
```

- `record_index` is **1-based** ("Record #14").
- `kind` ∈ `VALUE_MISMATCH | MISSING_RECORD | EXTRA_RECORD | LENGTH_SHIFT`.
- `status` ∈ `OK | BYTE_DRIFT | LENGTH_SHIFT`.
- Diffs are capped (default 1000); `truncated` signals the cap, counts stay true.

---

## 4. Failure taxonomy

Emitted by `runner.py`; mapped to HTTP by `main.py`.

| `kind` | HTTP | Meaning |
|---|---|---|
| `INPUT_INVALID` | 400 | `.dat` width ≠ parsed `01` width |
| `COBOL_COMPILE_ERROR` | 422 | `cobc` non-zero exit |
| `COBOL_RUNTIME_ERROR` | 422 | reference binary crashed |
| `PYTHON_RUNTIME_ERROR` | 422 | generated script crashed |
| `TIMEOUT` | 422 | process exceeded the time budget |
| `OUTPUT_MISSING` | 500 | process exited 0 but wrote no `output.dat` |
| `BYTE_DRIFT` | 200 | valid job, outputs differ (not an error) |
| `OK` | 200 | full parity |

Error object:

```json
{ "kind": "COBOL_COMPILE_ERROR", "stage": "compile",
  "message": "cobc failed with exit code 1", "detail": "<stderr>", "line": 42 }
```

---

## 5. Sample file conventions (agreed with Vikas)

- Program reads `input.dat`, writes `output.dat`, both in **CWD** (relative `ASSIGN`).
- `ORGANIZATION IS LINE SEQUENTIAL`; records newline-terminated and right-padded to
  the full `01` width.
- Every sample ships `input.dat` + known-good `output.dat`.
- ASCII only.
- `cobc -x src.cbl && ./src` must work standalone.
- CBACT04C must confirm `COMP-3` usage early — it drives byte math.
