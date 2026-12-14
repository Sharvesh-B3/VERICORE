"""VERICORE rounding-defect demo (self-contained; no Vikas samples required).

A COBOL interest calculation uses ``COMPUTE ... ROUNDED`` (half-up). A Python
translation that uses banker's rounding (``ROUND_HALF_EVEN``) drifts by one cent
only on exact half-cent ties. VERICORE localizes the drift to the exact record,
byte range and field; switching to ``ROUND_HALF_UP`` restores 100% parity.
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from backend import pipeline, runner  # noqa: E402
from examples.rounding import candidates  # noqa: E402

CBL = ROOT / "examples" / "rounding" / "INTEREST.cbl"
DAT = ROOT / "examples" / "rounding" / "input.dat"


def _stable(result: dict) -> dict:
    """Drop volatile timing fields so committed output is reproducible."""
    for key in ("reference", "candidate"):
        node = result.get(key)
        if isinstance(node, dict):
            node.pop("duration_ms", None)
    return result


def _print_report(label: str, result: dict) -> None:
    print(label)
    verification = result.get("verification") or {}
    layout = result.get("layout") or {}
    print(f"  status            : {result['status']}")
    if layout:
        print(f"  record width      : {layout['record_width']} bytes")
    if verification:
        print(f"  record parity     : {verification['record_parity_pct']}%")
        print(f"  field parity      : {verification['field_parity_pct']}%")
        for diff in verification["diffs"]:
            print(
                f"  Record #{diff['record_index']}, "
                f"bytes {diff['byte_start']}-{diff['byte_end']} "
                f"({diff['field_name']}): expected {diff['expected_value']} "
                f"got {diff['actual_value']}"
            )
    print()


def main() -> int:
    defective = pipeline.verify_job(
        "rounding-defect", CBL, DAT, candidates.DEFECTIVE
    )
    _print_report("DEFECTIVE translation (ROUND_HALF_EVEN):", defective)

    fixed = pipeline.verify_job("rounding-fixed", CBL, DAT, candidates.FIXED)
    _print_report("FIXED translation (ROUND_HALF_UP):", fixed)

    if defective["status"] != "BYTE_DRIFT":
        print("UNEXPECTED: defective candidate did not drift", file=sys.stderr)
        return 1
    if fixed["status"] != "OK":
        print("UNEXPECTED: fixed candidate did not reach parity", file=sys.stderr)
        return 1

    import json

    out = ROOT / "docs" / "rounding_demo.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(
        json.dumps(
            {"defective": _stable(defective), "fixed": _stable(fixed)}, indent=2
        ),
        encoding="utf-8",
    )
    print(f"wrote {out}")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    finally:
        runner.cleanup("rounding-defect")
        runner.cleanup("rounding-fixed")
