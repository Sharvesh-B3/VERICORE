"""Phase 3 tests: zero-AI byte comparison."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from backend import layout_parser as lp
from backend import verifier

FIXTURES = Path(__file__).parent / "fixtures"

LINES = [
    "0010012345ALICE     ",
    "0020000100BOB       ",
    "0039999999CHARLIE   ",
]


def write(path: Path, lines: list[str], newline: str = "\n") -> Path:
    path.write_bytes((newline.join(lines) + newline).encode("latin-1"))
    return path


class VerifierTests(unittest.TestCase):
    def setUp(self) -> None:
        self.layout = lp.parse_cobol(FIXTURES / "minimal.cbl")
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def compare(self, ref: Path, cand: Path, **kwargs) -> dict:
        return verifier.compare(ref, cand, self.layout, artifacts_dir=self.dir / "artifacts", **kwargs)

    def test_identical(self) -> None:
        ref = write(self.dir / "ref.dat", LINES)
        cand = write(self.dir / "cand.dat", LINES)
        result = self.compare(ref, cand)
        self.assertEqual(result["status"], verifier.STATUS_OK)
        self.assertEqual(result["record_parity_pct"], 100.0)
        self.assertEqual(result["field_parity_pct"], 100.0)
        self.assertEqual(result["diffs"], [])

    def test_padding_is_not_a_diff(self) -> None:
        ref = write(self.dir / "ref.dat", [line.rstrip() for line in LINES])
        cand = write(self.dir / "cand.dat", LINES)
        result = self.compare(ref, cand)
        self.assertEqual(result["status"], verifier.STATUS_OK)

    def test_crlf_is_not_a_diff(self) -> None:
        ref = write(self.dir / "ref.dat", LINES, newline="\r\n")
        cand = write(self.dir / "cand.dat", LINES, newline="\n")
        result = self.compare(ref, cand)
        self.assertEqual(result["status"], verifier.STATUS_OK)

    def test_single_byte_drift(self) -> None:
        ref = write(self.dir / "ref.dat", LINES)
        cand = write(self.dir / "cand.dat", ["0010012346ALICE     "] + LINES[1:])
        result = self.compare(ref, cand)
        self.assertEqual(result["status"], verifier.STATUS_BYTE_DRIFT)
        self.assertEqual(result["diff_counts"]["value_mismatch"], 1)
        diff = result["diffs"][0]
        self.assertEqual(diff["record_index"], 1)
        self.assertEqual(diff["field_name"], "IN-AMT")
        self.assertEqual(diff["byte_start"], 4)
        self.assertEqual(diff["byte_length"], 7)
        self.assertEqual(diff["expected_value"], "123.45")
        self.assertEqual(diff["actual_value"], "123.46")
        self.assertEqual(result["first_divergence"]["field_name"], "IN-AMT")

    def test_missing_record(self) -> None:
        ref = write(self.dir / "ref.dat", LINES)
        cand = write(self.dir / "cand.dat", LINES[:2])
        result = self.compare(ref, cand)
        self.assertEqual(result["status"], verifier.STATUS_LENGTH_SHIFT)
        self.assertEqual(result["diff_counts"]["missing"], 1)
        self.assertEqual(result["record_parity_pct"], 66.67)

    def test_extra_record(self) -> None:
        ref = write(self.dir / "ref.dat", LINES[:2])
        cand = write(self.dir / "cand.dat", LINES)
        result = self.compare(ref, cand)
        self.assertEqual(result["diff_counts"]["extra"], 1)

    def test_diff_cap(self) -> None:
        ref = write(self.dir / "ref.dat", LINES)
        cand = write(
            self.dir / "cand.dat",
            ["0010012346ALICE     ", "0020000101BOB       ", "0039999998CHARLIE   "],
        )
        result = self.compare(ref, cand, max_diffs=1)
        self.assertTrue(result["truncated"])
        self.assertEqual(len(result["diffs"]), 1)
        self.assertEqual(result["diff_counts"]["value_mismatch"], 3)

    def test_artifacts_written(self) -> None:
        ref = write(self.dir / "ref.dat", LINES)
        cand = write(self.dir / "cand.dat", ["0010012346ALICE     "] + LINES[1:])
        result = self.compare(ref, cand)
        diff_json = Path(result["artifacts"]["diff_json"])
        diff_csv = Path(result["artifacts"]["diff_csv"])
        self.assertTrue(diff_json.is_file())
        self.assertTrue(diff_csv.is_file())
        parsed = json.loads(diff_json.read_text(encoding="utf-8"))
        self.assertEqual(parsed["status"], verifier.STATUS_BYTE_DRIFT)
        self.assertIn("IN-AMT", diff_csv.read_text(encoding="utf-8"))

    def test_comp3_decode(self) -> None:
        source = (
            "       IDENTIFICATION DIVISION.\n"
            "       PROGRAM-ID. T.\n"
            "       DATA DIVISION.\n"
            "       WORKING-STORAGE SECTION.\n"
            "       01  R.\n"
            "           05  AMT PIC S9(9)V99 COMP-3.\n"
        )
        cbl = self.dir / "c.cbl"
        cbl.write_text(source, encoding="ascii")
        layout = lp.parse_cobol(cbl)
        ref = self.dir / "ref.dat"
        ref.write_bytes(b"\x00\x00\x01\x24\x55\x0c")
        cand = self.dir / "cand.dat"
        cand.write_bytes(b"\x00\x00\x01\x24\x55\x1c")
        result = verifier.compare(ref, cand, layout, artifacts_dir=self.dir / "a")
        diff = result["diffs"][0]
        self.assertEqual(diff["field_name"], "AMT")
        self.assertEqual(diff["expected_value"], "1245.50")
        self.assertEqual(diff["actual_value"], "1245.51")
        self.assertEqual((diff["byte_start"], diff["byte_end"]), (1, 6))


if __name__ == "__main__":
    unittest.main()
