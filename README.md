# VERICORE — Deterministic COBOL-to-Python Batch Modernization Workbench

**Team:** Lazy Enthusiasts | **Track:** Track 01 (PS 01 — Direction 01: Legacy Batch Translation)  
**Target Evaluation:** Round 2 Prototype Defense (December 12–13, 2026)

VERICORE translates fixed-width legacy COBOL batch programs into standalone Python 3.11+ scripts using `gemini-3.8-flash` structured JSON synthesis, deterministic `DATA DIVISION` (`PIC`) byte-offset extraction, dual-runtime execution against GnuCOBOL (`cobc -x`), and a zero-AI byte-offset comparator with human sign-off gating.

---

## 1. Repository Ownership & Architecture

    VERICORE/
    ├── backend/
    │   ├── main.py            # FastAPI REST endpoints & CORS (Aditya)
    │   ├── gemini_client.py   # gemini-3.8-flash Pydantic synthesis & caching (Aditya)
    │   ├── database.py        # SQLite job, diff & human sign-off persistence (Aditya)
    │   ├── schemas.py         # Shared REST/Pydantic data contracts (Aditya)
    │   ├── layout_parser.py   # Deterministic COBOL 01/05 PIC byte-offset parser (Sharvesh)
    │   ├── runner.py          # Isolated GnuCOBOL + Python dual-execution sandbox (Sharvesh)
    │   ├── verifier.py        # Zero-AI record & byte-offset comparator (Sharvesh)
    │   └── evaluate.py        # Fair Baseline vs. VERICORE benchmark harness (Vikas)
    ├── frontend/              # React + Vite + Tailwind review workbench (Roshni)
    ├── samples/               # Ported AWS CardDemo modules, .dat corpora & defect demo (Vikas)
    ├── benchmarks/            # results.json & results.csv evaluation outputs (Vikas)
    └── README.md              # Setup, licensing, scope & reproduction runbook (Vikas)

---

## 2. Prerequisites & Setup

### A. GnuCOBOL (`cobc`)
- **Linux (Ubuntu/Debian):** `sudo apt-get update && sudo apt-get install -y gnucobol`
- **macOS (Homebrew):** `brew install gnucobol`
- **Windows (MSYS2 UCRT64):**

      winget install --id MSYS2.MSYS2 -e --source winget
      C:\msys64\usr\bin\bash.exe -lc "pacman -Sy --noconfirm mingw-w64-ucrt-x86_64-gnucobol"

  Set these User environment variables on Windows so `cobc -x` resolves config paths and preserves fixed-width trailing spaces:

      [Environment]::SetEnvironmentVariable("COB_CONFIG_DIR", "C:\msys64\ucrt64\share\gnucobol\config", "User")
      [Environment]::SetEnvironmentVariable("COB_COPY_DIR", "C:\msys64\ucrt64\share\gnucobol\copy", "User")
      [Environment]::SetEnvironmentVariable("COB_LS_FIXED", "1", "User")

### B. Python Backend (Python 3.11+)

    cd backend
    python -m venv .venv
    # Windows: .venv\Scripts\activate | Linux/macOS: source .venv/bin/activate
    pip install fastapi uvicorn pydantic google-genai python-multipart

Configure `GEMINI_API_KEY` inside `backend/.env` and start the FastAPI server:

    uvicorn backend.main:app --reload --port 8000

### C. React + Vite Frontend (Node.js 18+)

    cd frontend
    npm install
    npm run dev

---

## 3. Reproducing the Live Demo & Benchmarks

### Live Defect-Injection & Repair Demo
1. Open the VERICORE UI (`http://localhost:5173`) and select **`Rounding Defect Demo`** from the One-Click Sample Selector (or upload `samples/CBACT04C.cbl` + `samples/data/rounding_defect_demo/input.dat`).
2. VERICORE compiles and runs `CBACT04C.cbl` via GnuCOBOL (`cobc -x`) alongside the candidate Python script, pinpointing the exact 1-cent Banker's rounding drift (`ROUND_HALF_EVEN` vs. COBOL `ROUND_HALF_UP`) at **Record #1–2, bytes 32–40 (`ACCT-CALC-INT`)**.
3. Patch `ROUND_HALF_EVEN` to `ROUND_HALF_UP` in the inline Python editor and click **Re-Run & Re-Verify** (zero Gemini tokens spent) to reach **100% record & field parity**.
4. Approve all mapped blocks to unlock **Export Verified Python & JSON/CSV Receipt**.

### Running the Evaluation Harness (`evaluate.py`)

    # Offline deterministic verification against live GnuCOBOL binaries:
    python backend/evaluate.py --mode standalone

    # Full end-to-end benchmark against live FastAPI + gemini-3.8-flash:
    python backend/evaluate.py --mode live --api-base http://127.0.0.1:8000

Outputs are written to `benchmarks/results.json` and `benchmarks/results.csv`.

---

## 4. Attribution & Explicit Scope Boundaries

- **LLM Attribution:** Powered by Google GenAI SDK (`gemini-3.8-flash`) with strict Pydantic Structured JSON Outputs.
- **Dataset Attribution:** COBOL batch modules (`CBTRN02C.cbl` and `CBACT04C.cbl`) are adapted from [`aws-samples/aws-mainframe-modernization-carddemo`](https://github.com/aws-samples/aws-mainframe-modernization-carddemo) under the **Apache License 2.0** (see `samples/SOURCES.md`).
- **Scope Limitations:**
  - Targets **fixed-width sequential `.dat` batch workloads** (`LINE SEQUENTIAL` with `COB_LS_FIXED=1`).
  - VSAM indexed dataset lookups (`XREFFILE`, `ACCTFILE`, `TCATBALF`, `DISCGRP`) in upstream CardDemo are stubbed to deterministic sequential adapters for standalone GnuCOBOL execution.
  - Online CICS BMS green-screen transactions, DB2 embedded SQL, and IMS/MQ subsystems are explicitly out of scope for this prototype.
