# VERICORE — Integration Status

**Branch:** `integration` (created from `sharvesh`)
**Updated:** 2026-12-07
**Owner:** Sharvesh (Person 2) — integration of Person 1 / 2 / 3 / 4 work

This branch is the **combined team tree**: deterministic core + FastAPI backend +
React frontend + curated CardDemo samples. It is **not** merged into `dev` or
`main` yet.

---

## 1. Branch topology

```
main / dev ── 09fdfda  samples only (Vikas PR #1)
                │
sharvesh ── dc07e7c   Person 2 core + samples + goldens (51 tests)
                │
integration ── merges all teammate branches on top of sharvesh
```

Merges applied (oldest → newest):

| Merge | Source | Notes |
|---|---|---|
| `c816182` | `dev_adi` | FastAPI backend, Gemini client, DB, schemas, warm cache. `.gitignore` conflict resolved by keeping both teams' rules. Person 2 core untouched. |
| `23f52d1` | `dev_vikas` | `evaluate.py` wired to the deterministic core (Option A), benchmarks. Add/add conflicts resolved in favour of his updated versions. Goldens and samples preserved. |
| `37ea1ac` | `dev_roshni` | React/Vite workbench. Clean merge (branch was already based on `sharvesh`). |

All original branches (`sharvesh`, `dev_adi`, `dev_vikas`, `dev_roshni`) still
exist; only `integration` moves forward.

---

## 2. What is integrated

| Area | Status |
|---|---|
| `backend/layout_parser.py` | ✅ current (`sharvesh`) — PIC layout + `.dat` validation |
| `backend/runner.py` | ✅ current — GnuCOBOL/Python sandbox, `COB_LS_FIXED=1`, Linux + Windows handling |
| `backend/verifier.py` | ✅ current — byte comparator, field mapping, diff artifacts |
| `backend/pipeline.py` | ✅ current — `layout_source` output/input fallback |
| FastAPI backend (`main.py`, `database.py`, `gemini_client.py`, `schemas.py`) | ✅ merged from `dev_adi` |
| `evaluate.py` + benchmarks | ✅ merged from `dev_vikas`, patched for the real core |
| React/Vite frontend | ✅ merged from `dev_roshni` |
| `samples/` + 5 golden `*_expected_output.dat` | ✅ intact from `sharvesh` |

---

## 3. Integration fixes applied on this branch

1. **`layout_source` in the API response**
   Added to `schemas.JobResponse` and `_build_job_response()`; previously
   Pydantic silently dropped it.

2. **Multipart field-name aliases**
   `POST /api/modernize` now accepts all team spellings:
   `cbl` / `dat` (backend), `cobol_file` / `dat_file` (UI),
   `cobol_file` / `data_file` (evaluator).

3. **Manifest sample paths**
   `sample_id=CBTRN02C` resolved `samples/*` paths relative to `samples/`,
   producing `samples/samples/...` and a 404. Manifest paths now resolve
   relative to the repo root.

4. **`evaluate.py` uses the real verifier output**
   It read `verification["mismatches"]`; the core emits `diffs`. Defect
   detection now reports correctly. It also uses `runner._cobc_invocation()`
   instead of assuming a bare `cobc` is on `PATH`.

5. **Benchmarks regenerated** from the fixed evaluator (see below).

---

## 4. Verification results

**Deterministic test suite:** `51 passed` (`python3 -m unittest discover -s tests`).

**Standalone benchmark** (`.venv/bin/python backend/evaluate.py --mode standalone`):

```json
{
  "verification_engine": "backend.pipeline.verify_job",
  "total_benchmarks": 5,
  "vericore_avg_record_parity_pct": 100.0,
  "vericore_avg_field_parity_pct": 100.0,
  "vericore_defect_detection_rate_pct": 100.0
}
```

Per case:

| Case | VERICORE record parity | Defect detected |
|---|---|---|
| CBTRN02C clean | 100.0% | — |
| CBTRN02C edge | 100.0% | — |
| CBACT04C clean | 100.0% | — |
| CBACT04C edge (rounding) | 100.0% | — |
| ROUNDING_DEFECT_DEMO | 100.0% | ✅ (1-cent drift caught and repaired) |

**API smoke test** (offline, `VERICORE_FAKE_GEMINI=1`):

- `GET /api/health` → `200`, `cobc` discovered, samples present
- `GET /api/samples` → manifest entries
- `POST /api/modernize` with `sample_id=CBTRN02C` → `200`,
  `layout_source: "input_fallback"`, 350-byte layout
- uploads accepted under all three field-name conventions
- `POST /api/jobs/{id}/reverify` with the fixed rounding candidate →
  `status: OK`, record/field parity `100.0 / 100.0`
- `GET /api/jobs/{id}/export` → ZIP with `CBACT04C.py`, `parity.json`,
  `parity.csv`

> Fake-mode `modernize` reports `BYTE_DRIFT` because the offline identity
> translator does not implement the COBOL logic. It is a plumbing test, not a
> translation-quality test. Real Gemini has not been run yet.

---

## 5. How to run

```bash
# 1. Backend deps (already installed in .venv on this machine)
python3 -m venv .venv
. .venv/bin/activate
pip install -r backend/requirements.txt

# 2. API key — put it in backend/.env (git-ignored, never commit)
cp backend/.env.example backend/.env
# edit backend/.env:
#   GEMINI_API_KEY=<your key>
#   VERICORE_FAKE_GEMINI=0

# 3. Start the API
uvicorn backend.main:app --port 8000

# 4. Live benchmark (with the key loaded)
python3 backend/evaluate.py --mode live

# 5. Frontend
cd frontend
npm install
# set USE_MOCK_DATA = false in src/config.js
npm run dev
```

Useful env overrides: `VERICORE_DATA_DIR`, `VERICORE_DB_PATH`,
`VERICORE_TMP`, `VERICORE_COBC`, `VERICORE_FAKE_GEMINI`.

---

## 6. Next steps

1. **Add the real `GEMINI_API_KEY` to `backend/.env`**, set
   `VERICORE_FAKE_GEMINI=0`.
2. Run `POST /api/modernize` with real Gemini on `CBTRN02C` and `CBACT04C`;
   confirm parity and `layout_source`.
3. Run `evaluate.py --mode live`; regenerate `benchmarks/results.{json,csv}`
   with live telemetry.
4. Flip the frontend to `USE_MOCK_DATA = false` and verify click-to-highlight,
   revert, sign-off, export, and benchmark panels against the live API.
5. Cold-run the full demo twice; then merge `integration` → `dev` → `main`
   (with team approval) and retag.

---

## 7. Known caveats

- Benchmarks in this repo are **standalone-mode** numbers generated on this
  Linux machine; latency is machine-specific.
- Live Gemini path has not been executed yet (no key at integration time).
- Windows sandbox branches are implemented and unit-tested for path selection,
  but not executed on Windows here.
- `main`/`dev` are still at `09fdfda`; this branch is the only place all four
  workstreams coexist.
