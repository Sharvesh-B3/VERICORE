# VERICORE — Development Phases (Person 2 / Sharvesh)

**Branch:** `sharvesh` · **Owner:** Sharvesh · **Track:** PS 01 — Legacy Batch Translation
**Scope:** `backend/layout_parser.py`, `backend/runner.py`, `backend/verifier.py`
**Defense:** Dec 12–13, 2026

This document breaks the deterministic verification core into sequential, independently
shippable phases. Each phase has a goal, a task checklist, concrete deliverables, and
acceptance criteria that must pass before moving on.

> **Guiding rule:** every module must be testable with **zero network, zero Gemini,
> zero frontend**. The AI never decides correctness — these three modules do.

---

**Progress:** Phases 0–3 ✅ · Phase 4 ◑ (deterministic side done, REST/UI pending) ·
Phases 5–6 ✅ · Real CardDemo samples integrated ✅
**Tests:** 51 passing · **Branch:** `sharvesh` (integration branch: `dev`) · **Tag:** `v2-demo`

---

## Phase Overview

| Phase | Name | Target | Depends on | Exit condition |
|---|---|---|---|---|
| **0** | Environment & Contract Freeze | Mon Dec 7 | — | `cobc` installed, JSON contract frozen & shared |
| **1** | Layout Parser | Tue Dec 8 | Phase 0 | Parses the 350-byte CBTRN02C record with exact byte offsets |
| **2** | Sandbox Runner | Wed Dec 9 | Phase 1 | Compiles & runs a real COBOL sample end-to-end |
| **3** | Byte Comparator | Thu Dec 10 | Phase 1, 2 | Pinpoints a 1-byte drift at exact record/byte/field |
| **4** | API & UI Integration | Thu Dec 10 | Phase 1–3 | `POST /api/modernize` and Roshni's diff table use live output |
| **5** | Rounding-Defect Demo & Hardening | Fri Dec 11 | Phase 4 | Drift detected → patched in-browser → 100% parity |
| **6** | Freeze & Defense Readiness | Fri Dec 11 EOD | Phase 5 | Cold-run demo works offline; repo tagged |

---

## Phase 0 — Environment & Contract Freeze

**Goal:** Remove every external blocker and lock the data shapes three people depend on.
**Status:** ✅ DONE (see commit `feat(phase-0)`). GnuCOBOL 3.2.0 installed to a user
prefix without root; contract frozen in `CONTRACT.md`; skeletons + fixtures in place.

### Tasks
- [x] Install GnuCOBOL: installed **3.2.0** into `~/.local/gnucobol` without root
      (`scripts/setup_gnucobol_local.sh`); `scripts/cobc` wrapper verified
- [x] Confirm Python runtime for the backend (3.14.4 present; FastAPI/Pydantic install
      still to be validated by Aditya, else pin 3.12)
- [ ] Confirm the real Gemini model ID (`gemini-3.8-flash` does not exist) with Aditya
      — **team action, not blocking Person 2**
- [x] Freeze the `layout` JSON block (fields, offsets, tree) — `CONTRACT.md` §2
- [x] Freeze the `verification` JSON block (diffs, parity, artifacts) — `CONTRACT.md` §3
- [x] Freeze the failure taxonomy: `INPUT_INVALID`, `COBOL_COMPILE_ERROR`,
      `COBOL_RUNTIME_ERROR`, `PYTHON_RUNTIME_ERROR`, `OUTPUT_MISSING`, `BYTE_DRIFT`, `OK`
- [x] Agree byte-offset convention: `start_byte` 1-based inclusive, `byte_length`,
      `end_byte = start_byte + byte_length - 1`
- [x] Scaffold the three backend files with signatures + dataclasses (no logic yet)
- [x] Write throwaway `.cbl` + `.dat` fixtures so Phase 1/2 are not blocked on Vikas
      (`tests/fixtures/minimal.cbl`, `.dat`, 20-byte record)

### Deliverables
- Frozen contract pasted into the team channel / `mock_response.json`
- `backend/layout_parser.py`, `backend/runner.py`, `backend/verifier.py` skeletons
- Local GnuCOBOL toolchain working

### Acceptance Criteria
- `cobc --version` succeeds
- Roshni and Aditya both acknowledge the frozen `layout` + `verification` shapes
- Skeletons import cleanly: `python -c "import backend.layout_parser, backend.runner, backend.verifier"`

---

## Phase 1 — Layout Parser (`layout_parser.py`)

**Goal:** Deterministically turn a COBOL `DATA DIVISION` into exact byte offsets.
**Status:** ✅ DONE (see commit `feat(phase-1)`). 12 unit tests green.

### Tasks
- [x] Source normalization: fixed-format (cols 7–72) + free-format, strip `*` and `*>`
      comments, join continuation lines
- [x] Locate `DATA DIVISION`; pick the record tied to the input file's `FD`/`SELECT`,
      fall back to first `01` with a warning
- [x] Tokenize entries `level name [clauses] .` until terminating period
- [x] PIC expansion table:
      - `X(n)` / `A(n)` / `9(n)` → n bytes
      - `V` → 0 bytes, increments `decimal_places`
      - `S` → 0 bytes (DISPLAY overpunch)
      - `P` → 0 bytes
      - `. , Z B 0 / $ + -` → 1 byte each (edited fields)
      - `COMP-3` / `PACKED-DECIMAL` → `ceil((digits + 1) / 2)`
      - `COMP` / `BINARY` / `COMP-4` → 2 / 4 / 8 by digit count
      - default `USAGE DISPLAY` → digit count
- [x] Modifiers: `OCCURS n TIMES` multiplies subtree width; `REDEFINES` does **not**
      resize (warning + flag); `OCCURS DEPENDING ON` → warning, use max
- [x] Assign offsets depth-first; group length = sum of non-REDEFINES children
- [x] Build both `flat` (declaration order) and `tree` (hierarchy) exports
- [x] `validate_dat()`: line-aware width check + binary modulo check, raises `InputInvalid`
- [x] `field_at(offset)` lookup for the verifier
- [x] Unit tests: `X(20)`, `9(06)V99`, `S9(7)V99`, `S9(9)V99 COMP-3`, `OCCURS 5`,
      nested groups, group total 350, bad `.dat` length

### Deliverables
- Working `parse_cobol`, `validate_dat`, `field_at`
- Test suite green with exact asserted offsets
- [ ] Golden file for the 350-byte CBTRN02C record — **pending Vikas's stub**

### Acceptance Criteria
- [x] Every field's `start_byte`/`byte_length` asserted in tests
- [x] `record_width` from group totals is exact (minimal fixture = 20)
- [x] Malformed `.dat` rejected with expected vs actual width
- [x] No third-party dependency required

---

## Phase 2 — Sandbox Runner (`runner.py`)

**Goal:** Run the original COBOL and the generated Python in isolated, time-boxed dirs.
**Status:** ✅ DONE (see commit `feat(phase-2)`). 8 runner tests green against real `cobc`.

### Tasks
- [x] `prepare_workspace(job_id)` → `/tmp/vericore_<id>/{cobol,python,artifacts}`
- [x] Copy `input.dat` into both subdirs; compile in `cobol/`
- [x] Compile: `cobc -x -o prog src.cbl` (30 s timeout), capture stderr
- [x] Classify compile failure → `COBOL_COMPILE_ERROR` (+ first error line)
- [x] Execute `./prog` (5 s timeout); execute `sys.executable gen.py`
- [x] Apply rlimits via `preexec_fn`: `RLIMIT_AS` 512 MB, `RLIMIT_CPU` 5 s,
      `RLIMIT_FSIZE` 64 MB, `RLIMIT_NOFILE` 64; minimal `env`
- [x] `TimeoutExpired` → `TIMEOUT`, distinct from `RUNTIME_ERROR`
- [x] Missing `output.dat` after zero exit → `OUTPUT_MISSING`; glob `*.dat` fallback
- [x] Cache the reference run per job (input SHA-256 keyed) so `/reverify` never recompiles
- [x] Tests: happy path, compile error, infinite loop, missing output

### Deliverables
- `run_reference`, `run_candidate`, `cleanup`
- Structured `RunResult` for Aditya to map into the failure taxonomy

### Acceptance Criteria
- [x] Real `.cbl` compiles and runs under `cobc -x` inside the sandbox
- [x] Compile error vs runtime error vs timeout are distinguishable
- [x] Second call for the same job reuses the cached reference
- [x] Documented honestly: process-level isolation, not a container/network sandbox

---

## Phase 3 — Byte Comparator (`verifier.py`)

**Goal:** Prove parity — or pinpoint the exact failing record, byte range and field.
**Status:** ✅ DONE (see commit `feat(phase-3)`). 9 verifier tests green.

### Tasks
- [x] Read records: newline-delimited (`LINE SEQUENTIAL`), strip `\r`; if no `\n`,
      chunk by `record_width` (fixed binary)
- [x] Pad each record to `record_width` before compare (GnuCOBOL trims trailing spaces)
- [x] Compare record-by-record; on mismatch, expand to field boundaries
- [x] Map each run to `field_at()` → `field_name`, `field_path`, `byte_start`, `byte_length`
- [x] Decode numeric values (DISPLAY overpunch, `COMP-3`) for display; keep raw bytes too
- [x] Structural diffs: `MISSING_RECORD`, `EXTRA_RECORD`, `LENGTH_SHIFT`
- [x] Metrics: `record_parity_pct`, `field_parity_pct` (leaf fields only, 2 dp)
- [x] Cap emitted diffs at `max_diffs`, set `truncated`, keep true counts
- [x] Emit `diff.json` + `diff.csv` into `artifacts/`
- [x] Tests: identical, 1-byte drift, missing, extra, CRLF/LF, pad, COMP-3

### Deliverables
- `compare()` returning the frozen `verification` block
- JSON + CSV diff logs

### Acceptance Criteria
- [x] A 1-byte drift reports `Record #N, bytes X–Y (FIELD): expected … got …`
- [x] Identical files report 100% record and field parity
- [x] No LLM call anywhere in the path
- [x] Trailing-space padding does not create false diffs

---

## Phase 4 — API & UI Integration

**Goal:** Make the core usable by Aditya's endpoints and Roshni's workbench.
**Status:** ◑ PARTIAL — deterministic side complete (`backend/pipeline.py`,
`INTEGRATION.md`, real `docs/sample_response.json`); REST/UI wiring pending the
other files landing.

### Tasks
- [x] Provide Aditya the call sequence:
      `parse_cobol → validate_dat → gemini → run_reference → run_candidate → compare`
      (`backend/pipeline.py::verify_job`, documented in `INTEGRATION.md`)
- [x] Provide Roshni one **real** sample response built from the frozen blocks
      (`docs/sample_response.json`, generated by `scripts/generate_sample_response.py`)
- [ ] Verify `POST /api/modernize` returns live `layout` + `verification`
      — **pending Aditya's `main.py`**
- [x] Verify the reverify path re-runs the comparator with the cached COBOL
      reference and zero Gemini tokens (`tests/test_pipeline.py::test_drift_then_fix`)
- [ ] Confirm Roshni's click-to-highlight binds to `byte_start` + `field_name`
      — **pending the React workbench**
- [ ] Confirm export endpoint can read `diff.json` / `diff.csv` artifacts
      — artifacts are produced; endpoint wiring pending

### Deliverables
- `backend/pipeline.py` integration seam
- `INTEGRATION.md` status→HTTP map and UI field bindings
- Shared real sample payload for the frontend

### Acceptance Criteria
- [x] Roshni's diff table has every value it needs in the sample payload
- [x] `/reverify` path performs no COBOL recompile and no Gemini call
- [x] Failure taxonomy maps cleanly to HTTP status codes

---

## Phase 5 — Rounding-Defect Demo & Hardening

**Goal:** The money shot — detect an injected 1-cent drift and prove recovery.
**Status:** ✅ DONE (see commit `feat(phase-5)`). The original stand-in
(`examples/rounding/`) is retained, and the real CardDemo `samples/CBACT04C.cbl`
now passes end-to-end as well (`tests/test_samples.py`).

### Tasks
- [x] Take Vikas's CBACT04C + injected rounding-defect corpus — **real sample
      integrated** (`samples/CBACT04C.cbl` + `samples/data/rounding_defect_demo/`),
      plus the offline stand-in (`examples/rounding/`)
- [x] Confirm verifier reports the exact record, byte range and field
      (`Record #1, bytes 32-40 (ACCT-CALC-INT): expected 0.03 got 0.02`)
- [x] Patch the Python in-browser → `Re-Run & Re-Verify` → 100% parity
      — proven at pipeline level (`ROUND_HALF_EVEN` → `ROUND_HALF_UP`, ref cached)
- [x] Harden: empty `.dat`, oversized `.dat`, missing output, malformed `.cbl`
- [x] Performance sanity: 1000 records verified in ~0.25 s
- [x] Write short module-level docstrings for handoff
- [x] `PIC X(n)` output records (CardDemo) map diffs through the input layout
      (`layout_source: "input_fallback"`)
- [x] Cross-check Vikas's shipped `*_expected_output.dat` goldens
      (`COB_LS_FIXED=1`, LF, full-width) against a live reference run —
      byte-identical for all five datasets

### Deliverables
- `examples/rounding/` (CBL + corpus + defective/fixed candidates + README)
- `scripts/run_rounding_demo.py` → writes `docs/rounding_demo.json`
- `tests/test_rounding_demo.py`

### Acceptance Criteria
- [x] Drift → exact localization → patch → 100.00% parity, all offline
- [x] Demo survives a fresh `/tmp` and a cold start
- [x] Injectable later into CBACT04C without changing the comparator

---

## Phase 6 — Freeze & Defense Readiness

**Goal:** Nothing changes after this point unless the demo breaks.
**Status:** ✅ DONE (tagged `v2-demo`). 39 tests + both demos pass twice from a
clean `/tmp`; generated samples are byte-for-byte reproducible.

### Tasks
- [x] Run full cold-start demo twice on a clean machine state
- [x] Tag the branch (`git tag v2-demo`)
- [x] Update plan/notes with known limitations (below)
- [x] Buffer time for integration surprises

### Acceptance Criteria
- [x] `git status` clean on `dev_sharvesh`
- [x] Demo reproducible from `scripts/run_rounding_demo.py` alone
- [x] No uncommitted experiments

---

## Known Limitations (state these honestly at defense)

- **Sequential `.dat` only.** VSAM/KSDS indexed files, CICS and DB2 are out of
  scope; samples must be ported to `LINE SEQUENTIAL` (Vikas's stubs do this).
- **Process-level isolation, not a container.** Separate dirs, timeouts and
  rlimits; no network namespace.
- **`REDEFINES`** overlays best-effort; overlaying fields share byte ranges and
  the diff prefers the narrowest / latest leaf.
- **`OCCURS ... DEPENDING ON`** is sized at the maximum occurrence (warning).
- **No `COPY` book resolution.** Layouts must be inline in the `.cbl`.
- **One record per file descriptor.** Programs with multiple `01` records per FD
  are not modelled.
- **Numeric decode** covers DISPLAY overpunch and `COMP-3`; exotic usages are
  flagged `UNSUPPORTED_USAGE` rather than guessed.
- **Output discovery** expects `output.dat`, or a single other `*.dat` in the
  working directory.
- **`PIC X(n)` output records** (CardDemo) carry no field structure; when the
  input record has the same width the pipeline maps diffs through the input
  layout (`layout_source: "input_fallback"`). If the output layout genuinely
  differs from the input, only whole-record diffs are possible.
- **Backend stack** (Aditya): Python 3.14 FastAPI/Pydantic wheel support still
  unverified; pin 3.12 if needed.

## Repository map (Person 2)

```
backend/layout_parser.py   DATA DIVISION -> byte offsets
backend/runner.py          isolated COBOL + Python execution
backend/verifier.py        zero-AI byte comparator
backend/pipeline.py        integration seam (layout -> run -> diff)
tests/                     51 tests across parser/runner/verifier/pipeline/samples
samples/                   Vikas's CardDemo CBTRN02C / CBACT04C + corpora
examples/rounding/         self-contained rounding-defect demo
scripts/                   local GnuCOBOL install, demos, sample generator
CONTRACT.md                frozen JSON contract + failure taxonomy
INTEGRATION.md             Aditya/Roshni wiring guide
docs/sample_response.json  real generated sample response
docs/rounding_demo.json    drift + fix results
```

---

## Cross-Team Contracts (quick reference)

| Owner | Consumes from you | You need from them |
|---|---|---|
| **Aditya** | `parse_cobol`, `validate_dat`, `run_*`, `compare`, `RunResult` | Endpoint wiring, HTTP mapping, model ID |
| **Roshni** | `layout.fields/tree`, `verification.diffs` | UI binding to `byte_start` / `field_name` |
| **Vikas** | record-width + conventions for samples | CBTRN02C/CBACT04C stubs, `.dat` corpora, COMP-3 confirmation |

### Sample File Conventions (must be agreed with Vikas)
- Program reads `input.dat`, writes `output.dat`, both in **CWD** (relative `ASSIGN`)
- `ORGANIZATION IS LINE SEQUENTIAL`, newline-terminated, right-padded to full `01` width
- Ships `input.dat` + known-good `output.dat`
- `cobc -x src.cbl && ./src` works standalone
- ASCII only

---

## Risk Register

| Risk | Impact | Mitigation |
|---|---|---|
| `cobc` not installed | Blocks Phase 2 | Install Day 1 (Phase 0 gate) |
| `gemini-3.8-flash` invalid | Prompt/schema/demo copy broken | Confirm real model ID Day 1 |
| COMP-3 byte math wrong | Every diff downstream wrong | Verify against real CBACT04C before claiming support |
| Line-ending / pad false positives | Noisy, untrustworthy diffs | Pad-to-width normalization, explicit tests |
| `REDEFINES` / `OCCURS DEPENDING ON` | Wrong offsets | Declare unsupported with warnings, don't half-support |
| Python 3.14 stack issues | Backend won't start | Confirm or pin 3.12 |
| Scope creep | Merge conflicts | File ownership only; don't touch others' files |
