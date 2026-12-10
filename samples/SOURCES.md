# VERICORE Sample Corpus & Attribution (`samples/SOURCES.md`)

## Upstream Source & License
- **Repository:** `aws-samples/aws-mainframe-modernization-carddemo`
- **License:** Apache License 2.0 (`Apache-2.0`)
- **Upstream URLs:**
  - `https://github.com/aws-samples/aws-mainframe-modernization-carddemo/blob/main/app/cbl/CBTRN02C.cbl`
  - `https://github.com/aws-samples/aws-mainframe-modernization-carddemo/blob/main/app/cbl/CBACT04C.cbl`

## Golden Reference Output Convention (`expected_output.dat`)
- All shipped `*_expected_output.dat` files in `samples/data/` are compiled and executed with GnuCOBOL (`cobc -x`) under **`COB_LS_FIXED=1`**, UTF-8 (no BOM), and Unix LF (`\n`) line endings.
- Trailing spaces are strictly preserved so every record matches its exact `DATA DIVISION` `01` width (**350 bytes** for `CBTRN02C` and **80 bytes** for `CBACT04C`), enabling deterministic byte-for-byte cross-checks between shipped golden outputs and live runtime references.

## GnuCOBOL (`cobc -x`) Sequential File-Adapter Modifications
1. **`CBTRN02C.cbl` (350-Byte Daily Transaction Posting):**
   - Inlined the `CVTRA06Y` 350-byte `DALYTRAN-RECORD` copybook layout directly into `DATA DIVISION` (`01`/`05` levels) for deterministic `PIC` byte-offset extraction.
   - Stubbed VSAM indexed file lookups (`XREFFILE`, `ACCTFILE`, `TCATBALF`) with deterministic sequential validation rules (`RJ01` missing card, `RJ02` zero amount, `APPR` valid posting) so `cobc -x` compiles and executes standalone.
2. **`CBACT04C.cbl` (80-Byte Account Interest Calculation):**
   - Replaced VSAM `ACCTFILE` / `DISCGRP` indexed I/O with sequential `input.dat` -> `output.dat` processing (`80`-byte records).
   - Preserved COBOL `COMPUTE ... ROUNDED` (`ROUND_HALF_UP`) semantics on `PIC 9(07)V99` and `PIC 9(09)V99` fields to test half-cent rounding boundaries.
3. **Live Demo Scenario (`samples/data/rounding_defect_demo/`):**
   - Uses `.005` half-cent tie balances (`10.00` and `250.00` at `3.0000%` for `30` days -> `0.025` and `0.625`) to trigger an exact 1-cent drift (`000000003` vs `000000002` at bytes `32-40`, and updated balance `00000001003` vs `00000001002` at bytes `41-51`) when translated with Banker's rounding (`ROUND_HALF_EVEN`).
