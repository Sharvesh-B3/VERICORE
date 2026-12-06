# VERICORE — Round 2 Prototype Task Breakdown
**Team:** Lazy Enthusiasts | **Track:** Track 01 (PS 01 — Direction 01: Legacy Batch Translation)  
**Target Evaluation:** Round 2 Online Meet Prototype Defense (December 12–13, 2026)

To avoid merge conflicts and allow all four team members to build in parallel using AI tools, each person owns isolated files and communicates strictly through a shared REST/JSON contract (`mock_response.json`).

---

## Person 1 (Aditya): FastAPI Backend, SQLite Persistence & Gemini Orchestration Lead
**Owned Files:** `backend/main.py`, `backend/gemini_client.py`, `backend/database.py`, `backend/schemas.py`, `backend/.env`

* **Gemini Structured Synthesis (`gemini_client.py`):**
  * Integrate the official Google GenAI SDK (`gemini-3.8-flash`) with strict Pydantic Structured JSON Outputs so the model never returns unstructured text.
  * Configure the prompt to accept line-numbered COBOL source plus the auto-extracted `PIC` layout schema (from Sharvesh's module) and return four structured fields:
    1. `python_code`: Standalone Python 3.11+ script using `decimal.Decimal` (`ROUND_HALF_UP` mapped only where COBOL clauses require it) and exact fixed-width string formatting.
    2. `traceability_map`: Paragraph-to-function mapping linking exact COBOL line ranges (`[start, end]`) to Python line ranges, business-rule summaries, and risk flags (`ROUNDING_RISK`, `UNTESTED_BRANCH`, `LOW`).
    3. `edge_case_inputs`: Generated characterization test records (zero values, boundary/max widths, rounding edges) matching the input `.dat` record length.
    4. `unverified_assumptions`: Explicit warnings for untested dead branches or unexercised COBOL paragraphs.
  * Implement bounded exponential backoff retries on `HTTP 429` rate limits, response caching (so repeated demo runs do not burn quota), and telemetry logging (latency in ms, prompt/output tokens, retry count).
* **REST API & SQLite Persistence (`main.py` & `database.py`):**
  * Set up a lightweight SQLite database storing job history, generated Python versions, byte-offset parity logs, and human sign-off states so demo state survives page reloads.
  * Build and expose the core REST endpoints:
    1. `POST /api/modernize`: Accepts `.cbl` + `.dat` $\rightarrow$ runs Sharvesh's `PIC` parser $\rightarrow$ calls `gemini-3.8-flash` $\rightarrow$ triggers Sharvesh's dual execution & comparator $\rightarrow$ saves and returns the complete job JSON.
    2. `POST /api/jobs/{job_id}/reverify`: Accepts human-edited Python code from Roshni's UI and re-runs Sharvesh's execution & comparator (zero Gemini tokens spent).
    3. `POST /api/jobs/{job_id}/review`: Records human sign-off (`APPROVED` / `REJECTED`) per paragraph/block and unlocks the export endpoint only when every flagged block is resolved.
    4. `GET /api/jobs/{job_id}/export`: Generates and downloads the verified `.py` file alongside the auditable JSON/CSV parity receipt.
    5. `GET /api/samples` & `GET /api/benchmark`: Serves Vikas's curated CardDemo modules and pre-computed baseline vs. VERICORE benchmark results.
  * Enable CORS middleware and return clean structured error classifications separating invalid inputs, GnuCOBOL syntax errors, `HTTP 429` limits, and semantic byte drifts.

---

## Person 2 (Sharvesh): COBOL `PIC` Parser, GnuCOBOL Sandbox & Zero-AI Byte Comparator Lead
**Owned Files:** `backend/layout_parser.py`, `backend/runner.py`, `backend/verifier.py`

* **COBOL `DATA DIVISION` Layout Extractor (`layout_parser.py`):**
  * Build a deterministic parser that reads `01` and `05` level records from a `.cbl` file's `DATA DIVISION`, expands `PIC` clauses (`X(20)`, `9(06)V99`, `S9(7)V99`, `COMP-3` display equivalents), and computes exact `start_byte`, `end_byte`, `byte_length`, and `decimal_places` for every field automatically.
  * Validate incoming `.dat` record lengths against the parsed `01` record width so malformed files are caught before execution.
* **Isolated Dual-Execution Sandbox (`runner.py`):**
  * Create isolated per-job working directories (`/tmp/vericore_<job_id>/cobol` and `/python`) with strict subprocess timeouts (e.g., 5 seconds), memory caps, and restricted file access.
  * Compile the original `.cbl` file via **GnuCOBOL (`cobc -x`)** and execute the native binary on `input.dat` to produce the reference `output.dat`.
  * Execute the Gemini-generated Python script in its isolated folder on the exact same `input.dat` to produce the candidate `output.dat`.
  * Catch and classify `cobc` compilation/syntax failures separately from runtime crashes or semantic output mismatches.
* **Zero-AI Byte-Offset Comparator (`verifier.py`):**
  * Compare COBOL reference `output.dat` and Python candidate `output.dat` record-by-record and byte-by-byte with zero LLM involvement.
  * Whenever a record differs, slice both lines using `layout_parser.py` byte offsets to pinpoint the exact failing record index, byte range, COBOL field name, expected value, and actual value (e.g., `Record #14, bytes 42-50 (AMOUNT): expected 00124550, got 00124551`).
  * Flag missing records, extra records, and record-length shifts, outputting overall record parity %, field parity %, and both JSON and CSV diff logs.

---

## Person 3 (Roshni): React + Vite Review Workbench & UI Lead
**Owned Files:** `frontend/` (`src/App.jsx`, `src/components/*`, `frontend/src/mock_response.json`)

* **Mock-First Parallel Setup:**
  * Build the entire React + Vite + Tailwind CSS workbench immediately against a static `mock_response.json` matching Aditya's API schema so UI development runs at full speed without waiting on backend completion.
* **Ingestion Bar, Sample Loader & Status Telemetry:**
  * Build a file upload bar for `.cbl` and `.dat` files alongside a **One-Click Sample Selector** (`CBTRN02C`, `CBACT04C`, and the `Rounding Defect Demo`) for smooth live presentation.
  * Display live telemetry badges (`gemini-3.8-flash`, latency in ms, token count, parity %) and distinct alert banners for GnuCOBOL syntax errors, `HTTP 429` rate-limit retries, and semantic byte drifts.
* **Split-Pane COBOL $\leftrightarrow$ Python Traceability Viewer:**
  * Render numbered COBOL source on the left and generated Python on the right.
  * Implement interactive click-to-highlight: clicking any paragraph-to-function card or failing diff row highlights the exact mapped COBOL lines and Python lines, showing the business-rule explanation and risk flags (`untested branches`, `rounding boundary`).
* **Byte-Offset Diff Inspector, Inline Repair & Human Sign-Off Gate:**
  * Render the deterministic diff table showing exact record numbers, byte ranges (`bytes 42-50`), field names (`AMOUNT`), expected vs. actual values, and missing/extra record flags.
  * Make the Python code pane editable in-browser with a **"Re-Run & Re-Verify"** button wired to `POST /api/jobs/{id}/reverify`.
  * Add **Approve** and **Reject** controls on every mapped block, keeping the **"Export Verified Python & JSON/CSV Receipt"** button disabled until human sign-off is completed.
  * Add a **"Baseline vs. VERICORE Benchmark"** view displaying the KPI comparison table from `GET /api/benchmark`.

---

## Person 4 (Vikas): AWS CardDemo Corpus, `evaluate.py` Benchmarking & Live Demo Lead
**Owned Files:** `samples/`, `backend/evaluate.py`, `benchmarks/`, `README.md`

* **Public COBOL Modules & GnuCOBOL Porting (`samples/`):**
  * Pull and verify the open-source modules from `aws-samples/aws-mainframe-modernization-carddemo` (Apache-2.0):
    1. **`CBTRN02C.cbl`:** Daily transaction posting using a 350-byte fixed-width sequential input file (port/stub any VSAM indexed file lookups so it compiles and executes deterministically under GnuCOBOL `cobc -x`).
    2. **`CBACT04C.cbl`:** Account interest-calculation module exercising `ROUNDED` decimal arithmetic (adapted/stubbed for standalone sequential `.dat` execution under `cobc -x` so rounding behavior is 100% verifiable).
  * Document exact source URLs, Apache-2.0 attribution, and any sequential file-adapter stubs in `samples/SOURCES.md`.
* **Batch Corpora & Live Demo Defect Injection (`samples/data/`):**
  * Build clean sequential `.dat` test corpora plus adversarial edge-case `.dat` files (zero balances, max field widths, half-cent rounding ties).
  * Prepare the pre-staged **"Inject Rounding Defect"** demo scenario: a 1-click button/file that introduces a controlled 1-cent rounding drift, proving VERICORE pinpoints the exact record, bytes, and COBOL paragraph, and reaches 100% corpus parity after an in-browser Python patch.
* **Fair Baseline Evaluation Harness (`evaluate.py` & `benchmarks/`):**
  * Write `evaluate.py` to run every sample module and `.dat` corpus through two workflows under identical conditions:
    1. **Direct Gemini Baseline:** Single-shot `gemini-3.8-flash` translation prompt without layout parsing, `Decimal` enforcement, or dual-runtime verification.
    2. **VERICORE Workbench:** Full `POST /api/modernize` pipeline.
  * Output real JSON and CSV benchmark tables (`benchmarks/results.json`, `results.csv`) capturing record parity %, field parity %, injected-defect detection rate, time-to-parity, token counts, cost per module, and honest failure/retry logs.
* **Repository & Evaluation Readiness (`README.md`):**
  * Write the complete `README.md` covering setup commands (`cobc`, Python, Node), model attribution (`gemini-3.8-flash`), dataset licenses, explicit scope limitations (sequential `.dat` vs. VSAM indexed adapters, CICS/DB2 exclusions), and exact steps to reproduce the demo and `evaluate.py`.