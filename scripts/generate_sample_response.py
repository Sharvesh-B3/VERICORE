#!/usr/bin/env python3
"""Generate a real sample API response for the frontend mock.

Runs the full pipeline (layout -> COBOL reference -> Python candidate -> diff)
against the minimal fixture with a deliberately defective candidate, then writes
``docs/sample_response.json`` and the diff artifacts under ``docs/sample/``.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from backend import pipeline, runner  # noqa: E402

JOB_ID = "sample"

DRIFT_CANDIDATE = """
from pathlib import Path

WIDTH = 20
records = Path("input.dat").read_bytes().split(b"\\n")
out = []
for i, record in enumerate(r for r in records if r):
    record = record.ljust(WIDTH, b" ")
    if i == 0:
        record = record[:9] + b"6" + record[10:]
    out.append(record.rstrip())
Path("output.dat").write_bytes(b"\\n".join(out) + b"\\n")
"""


def _stable(result: dict) -> dict:
    """Drop volatile timing fields so committed samples are reproducible."""
    for key in ("reference", "candidate"):
        node = result.get(key)
        if isinstance(node, dict):
            node.pop("duration_ms", None)
    return result


def main() -> None:
    try:
        result = pipeline.verify_job(
            JOB_ID,
            ROOT / "tests" / "fixtures" / "minimal.cbl",
            ROOT / "tests" / "fixtures" / "minimal.dat",
            DRIFT_CANDIDATE,
            artifacts_dir=ROOT / "docs" / "sample",
        )
    finally:
        runner.cleanup(JOB_ID)

    out = ROOT / "docs" / "sample_response.json"
    out.write_text(json.dumps(_stable(result), indent=2), encoding="utf-8")
    print(f"wrote {out} (status={result['status']})")


if __name__ == "__main__":
    main()
