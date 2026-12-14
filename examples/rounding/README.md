# Rounding-Defect Demo (self-contained)

This is a **stand-in** for Vikas's `CBACT04C` corpus until that sample lands. It
proves the VERICORE claim end-to-end without any external dependency or API key.

## What it does

`INTEREST.cbl` computes interest with `COMPUTE ... ROUNDED` (half-up):

| Record | Balance | Rate | Exact interest | COBOL (half-up) |
|---|---|---|---|---|
| 1 | 1234.50 | 0.050 | 61.725 | **61.73** |
| 2 | 100.00 | 0.025 | 2.500 | 2.50 |
| 3 | 3.33 | 0.050 | 0.1665 | 0.17 |
| 4 | 9999.99 | 0.125 | 1249.99875 | 1250.00 |

`candidates.DEFECTIVE` uses Python's `ROUND_HALF_EVEN` (banker's rounding). It is
identical everywhere except the exact half-cent tie on record 1:

```
Record #1, bytes 19-27 (OUT-INT): expected 61.73 got 61.72
```

`candidates.FIXED` uses `ROUND_HALF_UP` and reaches 100% record and field parity.

## Run it

```bash
python3 scripts/run_rounding_demo.py
```

Writes `docs/rounding_demo.json` with both pipeline results.

## Files

- `INTEREST.cbl` — reference COBOL (input record 18 bytes, output record 27 bytes)
- `input.dat` — 4-record corpus (ID, balance, rate)
- `candidates.py` — defective and fixed Python translations

Note the pipeline now parses **two** layouts: the input record validates the
`.dat`, the output record maps the diffs.
