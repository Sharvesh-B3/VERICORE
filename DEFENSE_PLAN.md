# VERICORE — Phased Action Plan (Integration → Defense)

**Branch:** `integration` · **Window:** Dec 10–13, 2026 · **Defense:** Dec 12–13
**Goal:** one reproducible, live end-to-end demo: React workbench → FastAPI →
deterministic verifier → real GnuCOBOL, on the official CardDemo samples.

> Phases are sequential. Each has an **exit gate**; do not start the next phase
> until the previous gate is green. Every phase has an offline fallback.

---

## Phase map

| Phase | Name | Target | Gate |
|---|---|---|---|
| **0** | Unblock the live environment | Dec 10 AM | Key loaded, Roshni's frontend merged, 51 tests green |
| **1** | Live backend verification | Dec 10 midday | Real Gemini run returns layout + verification |
| **2** | Live benchmark + workbench | Dec 10 evening | Live benchmark generated, UI works against API |
| **3** | Fix & polish | Dec 11 AM | No known P0 bugs |
| **4** | Freeze & rehearse | Dec 11 PM | Cold-run demo passes twice |
| **5** | Release merge | Dec 11 EOD | `dev` and `main` updated + tagged |
| **6** | Defense-day operations | Dec 12–13 | Demo runs on first try |

---

## Phase 0 — Unblock the live environment

**Owner:** Sharvesh (with you for the key)
**Goal:** everything needed for a live run is present.

### Tasks
- [ ] Fast-forward `integration` onto Roshni's final frontend:
  ```bash
  git fetch origin
  git switch integration
  git merge --ff-only origin/dev_roshni   # 3a3c768, frontend-only
  python3 -m unittest discover -s tests   # expect 51 OK
  ```
- [ ] Add the Gemini key (never commit it):
  ```bash
  cp backend/.env.example backend/.env
  # edit backend/.env:
  #   GEMINI_API_KEY=<key>
  #   VERICORE_FAKE_GEMINI=0
  ```
- [ ] Confirm `backend/.env` is ignored: `git check-ignore -v backend/.env`
- [ ] Confirm deps: `.venv/bin/python -c "import fastapi, uvicorn, pydantic, google.genai"`
- [ ] Install frontend deps: `cd frontend && npm install`

### Exit gate
- `integration` contains Roshni's latest UI
- API health reports `gemini_key_present: true`, `fake_gemini: false`
- 51 tests pass

### Fallback
If the key cannot be loaded, continue in `VERICORE_FAKE_GEMINI=1`; the live
phases below are the only ones that truly need it.

---

## Phase 1 — Live backend verification

**Owner:** Sharvesh
**Goal:** prove the real path — upload → Gemini → COBOL → compare.

### Tasks
- [ ] Start the API:
  ```bash
  .venv/bin/uvicorn backend.main:app --port 8000
  ```
- [ ] `GET /api/health` → key present, `cobc` resolved, samples present.
- [ ] `POST /api/modernize` with `sample_id=CBTRN02C`:
  - expect `layout_source: "input_fallback"`, width 350
  - record/field parity, diffs, first divergence recorded
- [ ] `POST /api/modernize` with `sample_id=CBACT04C`:
  - expect width 80, field-level diffs if the translation drifts
- [ ] Rounding demo:
  - run the faulty candidate if the translation is correct, or
  - `POST /api/jobs/{id}/reverify` with the fixed `ROUND_HALF_UP` candidate
  - expect `OK`, 100% record + field parity, no recompile/Gemini
- [ ] `GET /api/jobs/{id}` rehydrates after a reload.
- [ ] `GET /api/jobs/{id}/export` returns ZIP with `*.py`, `parity.json`, `parity.csv`.

### Exit gate
At least CBTRN02C and CBACT04C return a live response with the frozen contract;
the reverify loop reaches 100% on the rounding demo.

### Fallback
If Gemini is rate-limited/overloaded, record the error taxonomy response and use
the precomputed candidates in `frontend/src/py/` for the visual demo.

---

## Phase 2 — Live benchmark + workbench

**Owner:** Sharvesh + Vikas (numbers), Roshni (UI)
**Goal:** the headline claim and the UI both run on live data.

### Tasks
- [ ] Run the live benchmark:
  ```bash
  python3 backend/evaluate.py --mode live
  ```
- [ ] Verify in `benchmarks/results.json`:
  - `verification_engine` reflects the live path
  - `vericore_avg_record_parity_pct == 100.0`
  - `vericore_defect_detection_rate_pct == 100.0`
- [ ] Flip the UI to live: `frontend/src/config.js` → `USE_MOCK_DATA = false`.
- [ ] `npm run dev`, then click through:
  - upload `.cbl` + `.dat` and/or pick a manifest sample
  - layout inspector + byte ruler
  - diff table → click row → highlight
  - edit Python → re-verify → parity badge updates
  - sign-off, export gate, benchmark panel
- [ ] Confirm the UI sends `cobol_file` / `dat_file` and the API accepts them.

### Exit gate
A complete live click-through from the browser produces correct field-level diffs
and a successful reverify + export.

### Fallback
Use `USE_MOCK_DATA = true` for stage presence; keep the live run as the proof
segment if the network is unstable.

---

## Phase 3 — Fix & polish

**Owner:** all (triage by Sharvesh)
**Goal:** no known P0/P1 bugs.

### Tasks
- [ ] Triage defects from Phases 1–2 into P0 (demo-breaking), P1 (credibility), P2 (nice-to-have).
- [ ] Fix P0 only; freeze P2.
- [ ] Update `INTEGRATION_STATUS.md`: live results, benchmark numbers, branch state.
- [ ] Confirm no secrets or generated sandboxes are staged:
  ```bash
  git status --short
  git check-ignore backend/.env
  ```
- [ ] Commit + push `integration`.

### Exit gate
`git status` clean, live benchmark committed, status doc current.

### Fallback
If a fix is risky, revert to the last known-good `integration` commit and demo that.

---

## Phase 4 — Freeze & rehearse

**Owner:** Sharvesh
**Goal:** the demo survives a cold start and a fresh terminal.

### Tasks
- [ ] Stop all servers; clear `VERICORE_TMP`, DB, and `.venv` caches if safe.
- [ ] Cold-run from scratch:
  1. start API,
  2. start frontend,
  3. run CBTRN02C,
  4. run the rounding-defect repair,
  5. export the ZIP.
- [ ] Repeat the full run a second time; record timings.
- [ ] Test the offline fallback: `VERICORE_FAKE_GEMINI=1` + mock UI.
- [ ] Prepare a one-page demo script (what to click, what to say).

### Exit gate
Two consecutive cold runs pass; offline fallback works.

### Fallback
Keep the previous `integration` commit hash and the precomputed artifacts on hand.

---

## Phase 5 — Release merge

**Owner:** Sharvesh + team approval
**Goal:** the release line reflects the tested tree.

### Tasks
- [ ] Merge `integration` → `dev` (PR or fast-forward; team review).
- [ ] Smoke-test `dev` with the same Phase 4 script.
- [ ] Merge `dev` → `main` once `dev` is green.
- [ ] Tag the frozen commit:
  ```bash
  git tag -a v3-defense -m "VERICORE Round 2 defense build"
  git push origin v3-defense
  ```
- [ ] Keep `sharvesh`, `dev_adi`, `dev_vikas`, `dev_roshni` until after Dec 13.

### Exit gate
`main` == tested demo build; tag pushed; all branches still available.

### Fallback
If the merge is risky, tag `integration` directly and demo that.

---

## Phase 6 — Defense-day operations

**Owner:** Sharvesh (driver), team (narrative)
**Goal:** zero-surprise execution.

### Pre-flight (30 min before)
- [ ] `.venv` active; `backend/.env` present with key.
- [ ] `GET /api/health` green.
- [ ] Frontend dev server up; one sample preloaded.
- [ ] Fallback tab ready: fake mode + precomputed `docs/` artifacts.
- [ ] Battery/network check; no auto-updates.

### Demo order
1. Show the 350-byte CBTRN02C layout and field offsets.
2. Run a translation; show record/field parity.
3. Inject/show the 1-cent rounding drift at `ACCT-CALC-INT` (32–40).
4. Fix in the editor; re-verify; show 100% and zero-token reverify.
5. Export the `parity.json` / `parity.csv` receipt.
6. Show the benchmark panel (live numbers).

### Exit gate
Demo completes without manual patches; fallback never needed.

---

## Cross-phase risk register

| Risk | Mitigation | Owner |
|---|---|---|
| Gemini latency / 429 | Retry/repair already built; fallback candidates | Aditya |
| Live translation drifts | Demo the repair loop (still a win) | Sharvesh |
| UI/API field mismatch | Alias fix in `main.py`; verify in Phase 2 | Roshni |
| Key missing/leaked | `backend/.env` only; rotate if exposed | You |
| Merge regression | 51 tests + Phase 4 cold runs | Sharvesh |
| Benchmark dishonesty | Regenerate in `--mode live`; label standalone numbers | Vikas |

---

## Definition of done

- [ ] Live `POST /api/modernize` returns layout + verification for both samples.
- [ ] Reverified rounding fix reaches 100% with no recompile/tokens.
- [ ] Export ZIP contains `parity.json` + `parity.csv`.
- [ ] Live benchmark committed with 100% parity and 100% defect detection.
- [ ] Frontend live click-through works.
- [ ] Two cold runs pass.
- [ ] `main` tagged `v3-defense`; all work pushed.
