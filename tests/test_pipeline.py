"""Phase 4 tests: end-to-end pipeline and integration contract."""

from __future__ import annotations

import unittest
import uuid
from pathlib import Path

import tempfile

from backend import pipeline, runner

FIXTURES = Path(__file__).parent / "fixtures"

COPY_CANDIDATE = """
from pathlib import Path
WIDTH = 20
records = Path("input.dat").read_bytes().split(b"\\n")
out = [r.ljust(WIDTH, b" ") for r in records if r]
Path("output.dat").write_bytes(b"\\n".join(r.rstrip() for r in out) + b"\\n")
"""

DRIFT_CANDIDATE = """
from pathlib import Path
WIDTH = 20
records = Path("input.dat").read_bytes().split(b"\\n")
out = []
for i, r in enumerate(r for r in records if r):
    r = r.ljust(WIDTH, b" ")
    if i == 0:
        r = r[:9] + b"6" + r[10:]
    out.append(r.rstrip())
Path("output.dat").write_bytes(b"\\n".join(out) + b"\\n")
"""


class PipelineTests(unittest.TestCase):
    def setUp(self) -> None:
        self.job_id = "p" + uuid.uuid4().hex[:12]
        self.cbl = FIXTURES / "minimal.cbl"
        self.dat = FIXTURES / "minimal.dat"

    def tearDown(self) -> None:
        runner.cleanup(self.job_id)

    def test_full_parity(self) -> None:
        result = pipeline.verify_job(self.job_id, self.cbl, self.dat, COPY_CANDIDATE)
        self.assertEqual(result["status"], "OK", result["errors"])
        self.assertEqual(result["layout"]["record_width"], 20)
        self.assertEqual(result["verification"]["record_parity_pct"], 100.0)
        self.assertEqual(result["verification"]["field_parity_pct"], 100.0)
        self.assertEqual(result["errors"], [])

    def test_drift_then_fix(self) -> None:
        drift = pipeline.verify_job(self.job_id, self.cbl, self.dat, DRIFT_CANDIDATE)
        self.assertEqual(drift["status"], "BYTE_DRIFT")
        self.assertEqual(drift["verification"]["first_divergence"]["field_name"], "OUT-AMT")
        diff = drift["verification"]["diffs"][0]
        self.assertEqual(diff["expected_value"], "123.45")
        self.assertEqual(diff["actual_value"], "123.46")

        fixed = pipeline.verify_job(self.job_id, self.cbl, self.dat, COPY_CANDIDATE)
        self.assertEqual(fixed["status"], "OK")
        self.assertTrue(fixed["reference"]["cached"])
        self.assertEqual(fixed["verification"]["record_parity_pct"], 100.0)

    def test_candidate_runtime_error(self) -> None:
        result = pipeline.verify_job(self.job_id, self.cbl, self.dat, "raise SystemExit(2)\n")
        self.assertEqual(result["status"], runner.STATUS_PYTHON_RUNTIME)
        self.assertEqual(result["errors"][0]["kind"], runner.STATUS_PYTHON_RUNTIME)

    def test_input_invalid(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            bad = Path(tmp) / "bad.dat"
            bad.write_text("X" * 21 + "\n", encoding="ascii")
            result = pipeline.verify_job(self.job_id, self.cbl, bad, COPY_CANDIDATE)
        self.assertEqual(result["status"], pipeline.INPUT_INVALID)
        self.assertEqual(result["errors"][0]["kind"], pipeline.INPUT_INVALID)

    def test_taxonomy_shape(self) -> None:
        result = pipeline.verify_job(self.job_id, self.cbl, self.dat, "raise SystemExit(1)\n")
        error = result["errors"][0]
        self.assertEqual(set(error), {"kind", "stage", "message", "detail", "line"})

    def test_empty_input(self) -> None:
        empty_candidate = (
            "from pathlib import Path\n"
            'records = [r for r in Path("input.dat").read_bytes().split(b"\\n") if r]\n'
            'Path("output.dat").write_bytes(b"\\n".join(records))\n'
        )
        with tempfile.TemporaryDirectory() as tmp:
            empty = Path(tmp) / "empty.dat"
            empty.write_bytes(b"")
            result = pipeline.verify_job(self.job_id, self.cbl, empty, empty_candidate)
        self.assertEqual(result["status"], "OK", result["errors"])
        self.assertEqual(result["verification"]["records_expected"], 0)


if __name__ == "__main__":
    unittest.main()
