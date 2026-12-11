"""Phase 2 tests: sandboxed dual execution."""

from __future__ import annotations

import tempfile
import unittest
import uuid
from pathlib import Path

from backend import runner

FIXTURES = Path(__file__).parent / "fixtures"
GOOD_PYTHON = (
    "from pathlib import Path\n"
    'Path("output.dat").write_bytes(Path("input.dat").read_bytes())\n'
)


class RunnerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.job_id = "t" + uuid.uuid4().hex[:12]
        self.cbl = FIXTURES / "minimal.cbl"
        self.dat = FIXTURES / "minimal.dat"

    def tearDown(self) -> None:
        runner.cleanup(self.job_id)

    def test_reference_runs(self) -> None:
        result = runner.run_reference(self.job_id, self.cbl, self.dat)
        self.assertTrue(result.ok, result.to_dict())
        self.assertEqual(result.status, runner.STATUS_OK)
        self.assertIsNotNone(result.output_path)
        lines = result.output_path.read_text(encoding="ascii").splitlines()
        self.assertEqual(len(lines), 3)
        self.assertTrue(lines[0].startswith("0010012345"))

    def test_reference_is_cached(self) -> None:
        first = runner.run_reference(self.job_id, self.cbl, self.dat)
        second = runner.run_reference(self.job_id, self.cbl, self.dat)
        self.assertTrue(first.ok)
        self.assertTrue(second.ok)
        self.assertTrue(second.cached)
        self.assertEqual(second.output_path, first.output_path)

    def test_candidate_runs(self) -> None:
        result = runner.run_candidate(self.job_id, GOOD_PYTHON, self.dat)
        self.assertTrue(result.ok, result.to_dict())
        self.assertEqual(result.status, runner.STATUS_OK)
        self.assertIsNotNone(result.output_path)

    def test_candidate_runtime_error(self) -> None:
        result = runner.run_candidate(self.job_id, "raise SystemExit(3)\n", self.dat)
        self.assertFalse(result.ok)
        self.assertEqual(result.status, runner.STATUS_PYTHON_RUNTIME)

    def test_candidate_timeout(self) -> None:
        result = runner.run_candidate(self.job_id, "while True:\n    pass\n", self.dat, timeout_s=0.5)
        self.assertFalse(result.ok)
        self.assertEqual(result.status, runner.STATUS_TIMEOUT)

    def test_candidate_output_missing(self) -> None:
        result = runner.run_candidate(self.job_id, "x = 1\n", self.dat)
        self.assertFalse(result.ok)
        self.assertEqual(result.status, runner.STATUS_OUTPUT_MISSING)

    def test_compile_error(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            bad = Path(tmp) / "bad.cbl"
            bad.write_text(
                "       IDENTIFICATION DIVISION.\n"
                "       DATA DIVISION.\n"
                "       PROCEDURE DIVISION.\n"
                "           STOP RUN.\n",
                encoding="ascii",
            )
            result = runner.run_reference(self.job_id, bad, self.dat)
        self.assertFalse(result.ok)
        self.assertEqual(result.status, runner.STATUS_COMPILE_ERROR)
        self.assertIsNotNone(result.error_line)

    def test_rejects_path_traversal(self) -> None:
        with self.assertRaises(runner.RunnerError):
            runner.prepare_workspace("../escape")


if __name__ == "__main__":
    unittest.main()
