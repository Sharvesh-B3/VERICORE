[README.md](https://github.com/user-attachments/files/36289265/README.md)
# VERICORE — Deterministic COBOL-to-Python Modernization Workbench

> **Modernize with Proof.**
>
> **CODERED’26 · Round 2 Submission · Niveus Solutions Track**
>
> **Team:** Lazy Enthusiasts ( `Sharvesh B`,`Roshni Barui`, `K.P. Vikas`, `Aditya S`)

VERICORE eliminates silent financial drift and unverified AI hallucinations when migrating mission-critical legacy COBOL batch programs to modern Python. Instead of trusting single-shot LLM translations, VERICORE enforces a **4-stage hybrid verification workflow**: **Gemini translates, a Zero-AI Byte Comparator verifies down to the exact byte offset, and human engineers approve.**

## Core Architecture & 4-Stage Pipeline

```
COBOL (.cbl) + Fixed-Width Input (.dat)
   │
   ├─► 01 · PIC Layout Parser (backend/layout_parser.py)
   │        Extracts 1-based inclusive byte spans, PIC layouts, COMP-3 packed decimals,
   │        signed overpunch metadata, and automatic input_fallback mappings.
   │
   ├─► 02 · Constrained Gemini Synthesis (backend/gemini_client.py)
   │        Generates decimal.Decimal-safe Python with paragraph-to-line traceability
   │        using structured JSON outputs (gemini-3.8-flash / deterministic offline mode).
   │
   ├─► 03 · Dual Runtime Execution (backend/runner.py)
   │        Runs authoritative GnuCOBOL (cobc, COB_LS_FIXED=1) alongside the generated
   │        Python candidate against identical fixed-width .dat inputs in isolated workspaces.
   │
   └─► 04 · Zero-AI Byte Comparator & Export Gate (backend/verifier.py)
            Compares COBOL vs. Python output byte-by-byte with zero LLM involvement,
            flags untested COBOL branches (WARN BR UNTESTED), enables 0-token edit &
            re-verification, and locks artifact export until 100% parity + human sign-off.
```

## Key Features

* **Interactive 1-Based Fixed-Width Byte Ruler:** Visualizes 80-byte (`CBACT04C`) and 350-byte (`CBTRN02C`) COBOL records, highlighting `COMP-3`, signed numeric fields, `FILLER`, `input_fallback` mappings, and exact mismatch byte ranges (`Jump to First Divergence`).

* **Synchronized 3-Pane Inspection:** Clicking any diff row or traceability card highlights the corresponding Legacy COBOL lines, Traceability & Risk Review card, and editable Python code simultaneously.

* **Zero-Token Human Edit & Re-Verify Loop:** Edit generated Python directly in the browser and click **Re-Verify (`POST /api/jobs/{id}/reverify`)** to re-execute GnuCOBOL vs. Python locally in **~105 ms** with **0 LLM tokens**.

* **Strict Human Sign-Off & Audit Receipts:** Export remains locked until `status === "OK"` (`100%` record & field parity) and all flagged risk blocks are approved (`POST /api/jobs/{id}/review`), unlocking downloads for verified `.py` code and server-generated `diff.json` / `diff.csv` compliance receipts (`GET /api/jobs/{id}/artifacts/...`).

* **Pre-Loaded AWS CardDemo Scenarios + Custom Upload:** Includes `CBACT04C` (80-byte daily interest calculation), `CBTRN02C` (350-byte transaction posting), `ROUNDING_DEFECT_DEMO` (controlled 1-cent `ROUND_HALF_EVEN` vs. `ROUND_HALF_UP` drift), and custom `.cbl` + `.dat` file upload.

## Validation & Benchmark Results

Evaluated across curated **AWS CardDemo** batch programs (`CBACT04C`, `CBTRN02C`) and an automated **80-test `pytest` suite across 7 modules**:

| Metric | Direct LLM Baseline | VERICORE | Impact |
| :--- | :--- | :--- | :--- |
| **Record-Level Parity** *(5 cases × 3 records)* | `33.33%` | **`100.00%`** | **`+66.67%` full-record accuracy** |
| **Field-Level Parity** *(5 cases × 3 records)* | `90.66%` | **`100.00%`** | Catching single-cent drift per record |
| **Injected Rounding Defect Detection** | `0%` *(unverified)* | **`100%` (`1/1`)** | Caught at exact byte offset (`32–40`) |
| **Re-Verification Token Cost** | Full re-prompt | **`0 tokens`** | Deterministic local GnuCOBOL + Python |
| **Average Verification Latency** | — | **`104.91 ms`** | Sub-second developer feedback loop |
| **Average Module Cost** | — | **`$0.000861`** | 1× synthesis, N× 0-token verification |

> **Key Takeaway:** Even when a direct LLM achieves `90.66%` field-level accuracy, `66.67%` of fixed-width financial records still fail full-record parity due to subtle rounding or byte-offset drift.

## Repository Structure

```
VERICORE/
├── backend/
│   ├── main.py              # FastAPI REST endpoints (/modernize, /reverify, /review, /artifacts, /benchmark)
│   ├── layout_parser.py     # Deterministic COBOL DATA DIVISION & PIC layout parser
│   ├── gemini_client.py     # Constrained Gemini synthesis & traceability generator
│   ├── runner.py            # Sandboxed GnuCOBOL (COB_LS_FIXED=1) & Python dual execution
│   ├── verifier.py          # Zero-AI byte-by-byte comparator & branch coverage analyzer
│   ├── evaluate.py          # Standalone & comparative benchmark evaluation harness
│   ├── database.py          # SQLite job persistence & audit state
│   └── schemas.py           # Pydantic request/response contracts
├── frontend/
│   └── src/
│       ├── components/      # ByteRuler, Panes, Traceability, Diff, SignOff, Benchmark, Pipeline
│       ├── api.js           # Backend API client & server artifact download helpers
│       └── config.js        # Live API configuration
├── samples/
│   ├── CBACT04C.cbl         # AWS CardDemo 80-byte interest posting program
│   ├── CBTRN02C.cbl         # AWS CardDemo 350-byte transaction posting program
│   ├── data/                # Clean, edge-case, golden reference outputs & rounding defect fixtures
│   └── manifest.json        # Scenario metadata & expected record definitions
├── benchmarks/
│   ├── results.json         # Auditable benchmark output served at GET /api/benchmark
│   └── results.csv          # Tabular benchmark summary
└── tests/                   # 80 automated pytest unit & end-to-end API tests across 7 modules
```

## Quickstart & Local Setup

### Prerequisites

* **Python 3.10+**
* **Node.js 18+ & npm**
* **GnuCOBOL (`cobc`)** installed on `PATH` (e.g., `sudo apt-get install gnucobol` on Linux/WSL or `brew install gnu-cobol` on macOS)

### 1. Start the FastAPI Backend (`:8000`)

```bash
cd backend
python -m venv .venv
source .venv/bin/activate        # On Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env             # Set GEMINI_API_KEY or VERICORE_FAKE_GEMINI=1 for offline deterministic mode
cd ..
uvicorn backend.main:app --reload --port 8000
```

### 2. Start the React / Vite Workbench (`:5173`)

```bash
cd frontend
npm install
npm run dev
```

Open **`http://localhost:5173`** in your browser.

### 3. Run the Automated Test Suite & Benchmark Evaluator

```bash
# Run all 80 unit & integration tests
pytest -v

# Re-run the standalone benchmark evaluation
python -m backend.evaluate --mode standalone
```

## Future Implementation Roadmap

* **Phase 1 — Finale Sprint (Efficiency & Auto-Repair):** Bounded self-healing retry pass feeding exact byte-diff telemetry (`field_name`, `expected_raw`, `actual_raw`) back to Gemini with mandatory human sign-off; parallel chunked batch execution for multi-thousand-record `.dat` ledgers.

* **Phase 2 — Complex COBOL & CI/CD Gate:** Nested `COPY REPLACING` copybook expansion, `REDEFINES` union resolution, and a headless `vericore verify` CLI quality gate for pull-request pipelines.

* **Phase 3 — Enterprise Data & Audit Scale:** Extending deterministic parity checks to indexed VSAM datasets and DB2 SQL cursors, synthetic edge-case `.dat` generation for `WARN BR UNTESTED` branches, and compliance-ready audit certification bundles.

## Team Lazy Enthusiasts

* **K.P. Vikas** *(Team Leader)* — AWS CardDemo corpus curation (`samples/`), golden reference outputs & `evaluate.py` benchmark suite
* **Roshni Barui** — Hybrid Light/Dark Workbench UI, interactive byte ruler, traceability review & export gating
* **Aditya S** — FastAPI backend (`main.py`), Gemini synthesis (`gemini_client.py`), SQLite persistence & artifact endpoints
* **Sharvesh B** — COBOL `DATA DIVISION` parser (`layout_parser.py`), GnuCOBOL dual runtime (`runner.py`) & Zero-AI byte comparator (`verifier.py`)
