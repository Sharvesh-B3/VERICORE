"""Phase 1 tests: deterministic layout parsing and .dat validation."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from backend import layout_parser as lp

FIXTURES = Path(__file__).parent / "fixtures"


def parse_source(source: str) -> lp.Layout:
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "test.cbl"
        path.write_text(source, encoding="ascii")
        return lp.parse_cobol(path)


class MinimalFixtureTests(unittest.TestCase):
    def setUp(self) -> None:
        self.layout = lp.parse_cobol(FIXTURES / "minimal.cbl")
        self.by_name = {f.name: f for f in self.layout.flat}

    def test_record_width(self) -> None:
        self.assertEqual(self.layout.record_name, "IN-REC")
        self.assertEqual(self.layout.record_width, 20)

    def test_offsets(self) -> None:
        self.assertEqual((self.by_name["IN-ID"].start_byte, self.by_name["IN-ID"].byte_length), (1, 3))
        self.assertEqual((self.by_name["IN-AMT"].start_byte, self.by_name["IN-AMT"].byte_length), (4, 7))
        self.assertEqual((self.by_name["IN-NAME"].start_byte, self.by_name["IN-NAME"].byte_length), (11, 10))
        self.assertEqual(self.by_name["IN-AMT"].decimal_places, 2)
        self.assertEqual(self.by_name["IN-REC"].end_byte, 20)

    def test_field_at(self) -> None:
        self.assertEqual(lp.field_at(self.layout, 1).name, "IN-ID")
        self.assertEqual(lp.field_at(self.layout, 4).name, "IN-AMT")
        self.assertEqual(lp.field_at(self.layout, 10).name, "IN-AMT")
        self.assertEqual(lp.field_at(self.layout, 11).name, "IN-NAME")
        self.assertEqual(lp.field_at(self.layout, 20).name, "IN-NAME")
        self.assertIsNone(lp.field_at(self.layout, 21))

    def test_validate_dat(self) -> None:
        self.assertEqual(lp.validate_dat(self.layout, FIXTURES / "minimal.dat"), 3)

    def test_validate_dat_too_wide(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            bad = Path(tmp) / "bad.dat"
            bad.write_text("X" * 21 + "\n", encoding="ascii")
            with self.assertRaises(lp.InputInvalid):
                lp.validate_dat(self.layout, bad)

    def test_comments_ignored(self) -> None:
        self.assertEqual(self.layout.warnings, [])


class PicMathTests(unittest.TestCase):
    def test_comp3(self) -> None:
        layout = parse_source(
            "       IDENTIFICATION DIVISION.\n"
            "       PROGRAM-ID. T.\n"
            "       DATA DIVISION.\n"
            "       WORKING-STORAGE SECTION.\n"
            "       01  TEST-REC.\n"
            "           05  AMT   PIC S9(9)V99 COMP-3.\n"
        )
        amt = layout.flat[1]
        self.assertEqual(amt.byte_length, 6)
        self.assertEqual(amt.decimal_places, 2)
        self.assertTrue(amt.sign)
        self.assertEqual(layout.record_width, 6)

    def test_packed_unsigned(self) -> None:
        layout = parse_source(
            "       01  R.\n"
            "           05  N   PIC 9(5)V99 COMP-3.\n"
        )
        self.assertEqual(layout.flat[1].byte_length, 4)  # 7 digits + sign nibble

    def test_occurs(self) -> None:
        layout = parse_source(
            "       01  R.\n"
            "           05  HDR  PIC X(2).\n"
            "           05  ARR  PIC X(5) OCCURS 4 TIMES.\n"
            "           05  END  PIC 9(3).\n"
        )
        fields = {f.name: f for f in layout.flat}
        self.assertEqual(fields["ARR"].byte_length, 20)
        self.assertEqual(fields["ARR"].start_byte, 3)
        self.assertEqual(fields["END"].start_byte, 23)
        self.assertEqual(layout.record_width, 25)
        self.assertIn("OCCURS", fields["ARR"].flags)

    def test_redefines_overlays(self) -> None:
        layout = parse_source(
            "       01  R.\n"
            "           05  RAW  PIC X(10).\n"
            "           05  NUM  REDEFINES RAW PIC 9(10).\n"
            "           05  TAIL PIC X(2).\n"
        )
        fields = {f.name: f for f in layout.flat}
        self.assertEqual(fields["RAW"].start_byte, 1)
        self.assertEqual(fields["NUM"].start_byte, 1)
        self.assertEqual(fields["TAIL"].start_byte, 11)
        self.assertEqual(layout.record_width, 12)
        self.assertTrue(any("REDEFINES" in w for w in layout.warnings))

    def test_edited_and_alphanumeric(self) -> None:
        layout = parse_source(
            "       01  R.\n"
            "           05  NAME  PIC X(20).\n"
            "           05  PRICE PIC Z(3).99.\n"
        )
        fields = {f.name: f for f in layout.flat}
        self.assertEqual(fields["NAME"].byte_length, 20)
        self.assertEqual(fields["PRICE"].byte_length, 6)
        self.assertIn("EDITED", fields["PRICE"].flags)

    def test_signed_display(self) -> None:
        layout = parse_source(
            "       01  R.\n"
            "           05  A  PIC S9(7)V99.\n"
            "           05  B  PIC S9(7)V99 SIGN IS LEADING SEPARATE.\n"
        )
        fields = {f.name: f for f in layout.flat}
        self.assertEqual(fields["A"].byte_length, 9)
        self.assertEqual(fields["B"].byte_length, 10)
        self.assertIn("SIGN_SEPARATE", fields["B"].flags)


if __name__ == "__main__":
    unittest.main()
