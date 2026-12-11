"""Phase 5 tests: end-to-end rounding-defect detection and fix."""

from __future__ import annotations

import unittest
import uuid
from pathlib import Path

from backend import layout_parser as lp
from backend import pipeline, runner
from examples.rounding import candidates

ROOT = Path(__file__).resolve().parent.parent
CBL = ROOT / "examples" / "rounding" / "INTEREST.cbl"
DAT = ROOT / "examples" / "rounding" / "input.dat"


class RoundingDemoTests(unittest.TestCase):
    def setUp(self) -> None:
        self.defect_job = "rd" + uuid.uuid4().hex[:10]
        self.fix_job = "rf" + uuid.uuid4().hex[:10]

    def tearDown(self) -> None:
        runner.cleanup(self.defect_job)
        runner.cleanup(self.fix_job)

    def test_input_and_output_widths_differ(self) -> None:
        input_layout = lp.parse_cobol(CBL, assign_contains="input")
        output_layout = lp.parse_cobol(CBL, assign_contains="output")
        self.assertEqual(input_layout.record_width, 18)
        self.assertEqual(input_layout.record_name, "IN-REC")
        self.assertEqual(output_layout.record_width, 27)
        self.assertEqual(output_layout.record_name, "OUT-REC")

    def test_rounding_drift_is_localised(self) -> None:
        result = pipeline.verify_job(self.defect_job, CBL, DAT, candidates.DEFECTIVE)
        self.assertEqual(result["status"], "BYTE_DRIFT")
        self.assertEqual(result["layout"]["record_width"], 27)
        self.assertEqual(len(result["verification"]["diffs"]), 1)

        diff = result["verification"]["diffs"][0]
        self.assertEqual(diff["record_index"], 1)
        self.assertEqual(diff["field_name"], "OUT-INT")
        self.assertEqual(diff["byte_start"], 19)
        self.assertEqual(diff["byte_end"], 27)
        self.assertEqual(diff["expected_value"], "61.73")
        self.assertEqual(diff["actual_value"], "61.72")

    def test_half_up_reaches_parity(self) -> None:
        result = pipeline.verify_job(self.fix_job, CBL, DAT, candidates.FIXED)
        self.assertEqual(result["status"], "OK")
        self.assertEqual(result["verification"]["record_parity_pct"], 100.0)
        self.assertEqual(result["verification"]["field_parity_pct"], 100.0)

    def test_fix_reuses_reference(self) -> None:
        pipeline.verify_job(self.fix_job, CBL, DAT, candidates.DEFECTIVE)
        fixed = pipeline.verify_job(self.fix_job, CBL, DAT, candidates.FIXED)
        self.assertTrue(fixed["reference"]["cached"])


if __name__ == "__main__":
    unittest.main()
