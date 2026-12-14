"""Tests against Vikas's real CardDemo samples (``samples/``).

Skipped automatically when the samples have not been pulled into the
checkout, so the deterministic-core tests still run standalone.
"""

from __future__ import annotations

import json
import unittest
import uuid
from pathlib import Path

from backend import layout_parser as lp
from backend import pipeline, runner

ROOT = Path(__file__).resolve().parent.parent
SAMPLES = ROOT / "samples"
CBACT04C = SAMPLES / "CBACT04C.cbl"
CBTRN02C = SAMPLES / "CBTRN02C.cbl"
DATA = SAMPLES / "data"
MANIFEST = SAMPLES / "manifest.json"

HAS_SAMPLES = CBACT04C.is_file() and CBTRN02C.is_file()
HAS_MANIFEST = HAS_SAMPLES and MANIFEST.is_file()

CBTRN02C_CANDIDATE = r'''
from pathlib import Path
WIDTH = 350
BATCH = b"2026-12-07-12.00.00.000000"
rows = []
for raw in Path("input.dat").read_bytes().split(b"\n"):
    if not raw:
        continue
    rec = raw.ljust(WIDTH, b" ")[:WIDTH]
    if rec[262:278].strip() == b"":
        rec = rec[:330] + b"RJ01" + rec[334:]
    elif int(rec[132:143]) == 0:
        rec = rec[:330] + b"RJ02" + rec[334:]
    else:
        rec = rec[:304] + BATCH + rec[330:]
        rec = rec[:330] + b"APPR" + rec[334:]
    rows.append(rec)
Path("output.dat").write_bytes(b"\n".join(rows) + b"\n")
'''


def _fixed_interest_candidate() -> str:
    faulty = (DATA / "rounding_defect_demo" / "faulty_cbact04c.py").read_text()
    return faulty.replace("ROUND_HALF_EVEN", "ROUND_HALF_UP")


@unittest.skipUnless(HAS_SAMPLES, "samples/ not present")
class SampleLayoutTests(unittest.TestCase):
    def test_cbact04c_layouts(self) -> None:
        source = lp.parse_cobol(CBACT04C, assign_contains="input")
        output = lp.parse_cobol(CBACT04C, assign_contains="output")
        self.assertEqual(source.record_width, 80)
        self.assertEqual(output.record_width, 80)
        self.assertEqual(len(source.leaves()), 8)
        self.assertEqual(len(output.leaves()), 1)  # PIC X(80) blob

    def test_cbtrn02c_layouts(self) -> None:
        source = lp.parse_cobol(CBTRN02C, assign_contains="input")
        output = lp.parse_cobol(CBTRN02C, assign_contains="output")
        self.assertEqual(source.record_width, 350)
        self.assertEqual(output.record_width, 350)
        self.assertEqual(len(source.leaves()), 15)
        self.assertEqual(len(output.leaves()), 1)

    def test_dat_corpora_validate(self) -> None:
        pairs = [
            (CBACT04C, "cbact04c/clean_input.dat", 3),
            (CBACT04C, "cbact04c/edge_cases.dat", 3),
            (CBTRN02C, "cbtrn02c/clean_input.dat", 3),
            (CBTRN02C, "cbtrn02c/edge_cases.dat", 3),
        ]
        for cbl, rel, expected in pairs:
            layout = lp.parse_cobol(cbl, assign_contains="input")
            records = lp.validate_dat(layout, DATA / rel)
            self.assertEqual(records, expected, rel)


@unittest.skipUnless(HAS_SAMPLES, "samples/ not present")
class SamplePipelineTests(unittest.TestCase):
    def setUp(self) -> None:
        self.job_id = "s" + uuid.uuid4().hex[:12]

    def tearDown(self) -> None:
        runner.cleanup(self.job_id)

    def test_cob_ls_fixed_keeps_record_width(self) -> None:
        result = runner.run_reference(
            self.job_id, CBACT04C, DATA / "cbact04c" / "clean_input.dat"
        )
        self.assertTrue(result.ok, result.to_dict())
        lengths = [len(line) for line in result.output_path.read_bytes().split(b"\n") if line]
        self.assertEqual(lengths, [80, 80, 80])

    def test_cbtrn02c_parity_on_clean_and_edge(self) -> None:
        for rel in ("cbtrn02c/clean_input.dat", "cbtrn02c/edge_cases.dat"):
            result = pipeline.verify_job(
                self.job_id, CBTRN02C, DATA / rel, CBTRN02C_CANDIDATE
            )
            self.assertEqual(result["status"], "OK", (rel, result["errors"]))
            self.assertEqual(result["layout_source"], "input_fallback")
            self.assertEqual(result["verification"]["record_parity_pct"], 100.0)
            self.assertEqual(result["verification"]["field_parity_pct"], 100.0)

    def test_cbact04c_rounding_drift_is_localised(self) -> None:
        faulty = (DATA / "rounding_defect_demo" / "faulty_cbact04c.py").read_text()
        result = pipeline.verify_job(
            self.job_id, CBACT04C, DATA / "cbact04c" / "edge_cases.dat", faulty
        )
        self.assertEqual(result["status"], "BYTE_DRIFT")
        self.assertEqual(result["layout_source"], "input_fallback")
        self.assertEqual(result["verification"]["diff_counts"]["value_mismatch"], 4)

        diffs = {
            (d["record_index"], d["field_name"]): d
            for d in result["verification"]["diffs"]
        }
        calc = diffs[(1, "ACCT-CALC-INT")]
        self.assertEqual((calc["byte_start"], calc["byte_end"]), (32, 40))
        self.assertEqual((calc["expected_value"], calc["actual_value"]), ("0.03", "0.02"))

        balance = diffs[(1, "ACCT-NEW-BAL")]
        self.assertEqual((balance["expected_value"], balance["actual_value"]), ("10.03", "10.02"))

        self.assertEqual(
            result["verification"]["first_divergence"]["field_name"], "ACCT-CALC-INT"
        )

    def test_cbact04c_half_up_reaches_parity(self) -> None:
        result = pipeline.verify_job(
            self.job_id, CBACT04C, DATA / "cbact04c" / "edge_cases.dat",
            _fixed_interest_candidate(),
        )
        self.assertEqual(result["status"], "OK", result["errors"])
        self.assertEqual(result["verification"]["record_parity_pct"], 100.0)
        self.assertEqual(result["verification"]["field_parity_pct"], 100.0)


@unittest.skipUnless(HAS_MANIFEST, "samples/manifest.json not present")
class GoldenOutputTests(unittest.TestCase):
    """Cross-check Vikas's shipped ``*_expected_output.dat`` against a live
    GnuCOBOL reference run (COB_LS_FIXED=1, LF, trailing spaces preserved)."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))

    def _cases(self):
        for entry in self.manifest["samples"]:
            for dat_key, out_key in (
                ("dat_path", "expected_output_path"),
                ("edge_dat_path", "edge_expected_output_path"),
            ):
                if dat_key in entry and out_key in entry:
                    yield entry, ROOT / entry[dat_key], ROOT / entry[out_key]

    def test_manifest_convention(self) -> None:
        convention = self.manifest["golden_output_convention"]
        self.assertEqual(convention["env"], "COB_LS_FIXED=1")
        self.assertEqual(convention["line_ending"], "LF")
        self.assertEqual(convention["trailing_spaces"], "preserved_full_width")

    def test_shipped_goldens_match_live_reference(self) -> None:
        for entry, dat, golden in self._cases():
            with self.subTest(sample=entry["id"], dat=dat.name):
                self.assertTrue(dat.is_file(), dat)
                self.assertTrue(golden.is_file(), golden)

                job = "g" + uuid.uuid4().hex[:12]
                try:
                    result = runner.run_reference(job, ROOT / entry["cbl_path"], dat)
                    self.assertTrue(result.ok, result.to_dict())
                    live = result.output_path.read_bytes()
                finally:
                    runner.cleanup(job)

                self.assertEqual(
                    live, golden.read_bytes(),
                    f"{entry['id']}/{dat.name}: live reference != shipped golden",
                )
                widths = {len(line) for line in live.split(b"\n") if line}
                self.assertEqual(widths, {entry["record_width"]})


class ToolchainEnvTests(unittest.TestCase):
    def test_cob_ls_fixed_default(self) -> None:
        env = runner._sandbox_env(Path("/tmp"))
        self.assertEqual(env["COB_LS_FIXED"], "1")

    def test_cob_ls_fixed_override(self) -> None:
        import os

        previous = os.environ.get("VERICORE_COB_LS_FIXED")
        os.environ["VERICORE_COB_LS_FIXED"] = "0"
        try:
            env = runner._sandbox_env(Path("/tmp"))
        finally:
            if previous is None:
                os.environ.pop("VERICORE_COB_LS_FIXED", None)
            else:
                os.environ["VERICORE_COB_LS_FIXED"] = previous
        self.assertEqual(env["COB_LS_FIXED"], "0")

    def test_runtime_dirs_exist_when_reported(self) -> None:
        _, _, extra = runner._cobc_invocation()
        for key in ("COB_CONFIG_DIR", "COB_COPY_DIR"):
            if key in extra:
                self.assertTrue(Path(extra[key]).is_dir(), (key, extra[key]))


if __name__ == "__main__":
    unittest.main()
