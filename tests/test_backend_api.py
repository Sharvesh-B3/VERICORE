"""Person 1 REST-contract tests.

These pin the adapter layer that the demo frontend depends on:

* ``sample_id`` resolution (manifest ids, frontend ids, aliases),
* the flat ``/api/modernize`` wire shape,
* the review body spelling used by ``frontend/src/api.js``,
* the ``/api/benchmark`` KPI projection,
* the error envelope (frozen ``error`` object + flat ``errors`` array),
* warm-cache sample discovery (``python -m backend.warm_cache --samples``),
* Gemini draft normalisation (clamped line ranges, width-correct edge records).

They are deliberately pure-function tests: ``starlette.testclient`` needs
``httpx``, which the demo venv does not install.
"""

from __future__ import annotations

import json
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from fastapi.responses import FileResponse

from backend import gemini_client, main, schemas, warm_cache

REPO_ROOT = Path(__file__).resolve().parent.parent
SAMPLES = REPO_ROOT / "samples"
HAS_MANIFEST = (SAMPLES / "manifest.json").is_file()


@unittest.skipUnless(HAS_MANIFEST, "samples/manifest.json not present")
class SampleResolutionTests(unittest.TestCase):
    def test_manifest_ids_and_frontend_aliases_resolve(self) -> None:
        for sample_id in (
            "CBTRN02C",
            "cbtrn02c",
            "CBACT04C",
            "cbact04c",
            "ROUNDING_DEFECT_DEMO",
            "demo",
        ):
            with self.subTest(sample_id=sample_id):
                cbl, dat, hint = main._load_sample(sample_id)
                self.assertTrue(cbl)
                self.assertTrue(dat)
                self.assertTrue(hint)

    def test_unknown_sample_reports_every_path_it_tried(self) -> None:
        with self.assertRaises(main.RequestError) as ctx:
            main._load_sample("no-such-sample")
        self.assertEqual(ctx.exception.status_code, 404)
        self.assertIn("Tried:", ctx.exception.detail)

    def test_manifest_entries_are_available(self) -> None:
        samples = main.samples()["samples"]
        self.assertTrue(samples)
        for entry in samples:
            with self.subTest(entry=entry.get("id")):
                self.assertIn("cbl", entry)
                self.assertIn("dat", entry)
                self.assertTrue(entry["available"])


class WirePayloadTests(unittest.TestCase):
    def _job(self) -> schemas.JobResponse:
        return schemas.JobResponse(
            job_id="job_test",
            module_name="CBACT04C",
            created_at="2026-01-01T00:00:00Z",
            status="OK",
            cobol_source="       IDENTIFICATION DIVISION.\n",
            translation=schemas.TranslationBlock(
                python_code="def main():\n    return 0\n",
                traceability_map=[
                    schemas.TraceabilityEntry(
                        block_id="blk_2000",
                        paragraph="2000-COMPUTE-INTEREST",
                        cobol_start_line=10,
                        cobol_end_line=14,
                        python_start_line=3,
                        python_end_line=5,
                        business_rule="Round half up to two decimals",
                        risk_flags=["ROUNDING_RISK", "UNTESTED_BRANCH"],
                        output_fields=["ACCT-CALC-INT"],
                        requires_signoff=True,
                    )
                ],
                unverified_assumptions=[
                    schemas.UnverifiedAssumption(
                        statement="BYTE 88 branch never exercised",
                        severity="LOW",
                        cobol_lines=[20],
                    )
                ],
            ),
            telemetry=schemas.Telemetry(
                model="gemini-3.8-flash", prompt_tokens=10, output_tokens=5
            ),
            review=schemas.ReviewState(
                blocks=[
                    schemas.ReviewDecision(
                        block_id="blk_2000",
                        decision="APPROVED",
                        decided_at="2026-01-01T00:05:00Z",
                    )
                ],
                pending_block_ids=[],
                all_resolved=True,
            ),
        )

    def test_flat_keys_the_frontend_reads(self) -> None:
        wire = schemas.wire_payload(self._job())
        self.assertNotIn("translation", wire)
        # The editable Python pane + Re-Verify loop reads these off the top
        # level, next to the deterministic pipeline output.
        for key in (
            "cobol_source",
            "python_code",
            "telemetry",
            "traceability_map",
            "untested_branches",
        ):
            with self.subTest(key=key):
                self.assertIsNotNone(wire.get(key), f"{key} missing from wire payload")
        self.assertEqual(wire["python_code"], "def main():\n    return 0\n")
        self.assertTrue(wire["cobol_source"].startswith("       IDENTIFICATION"))
        self.assertEqual(wire["status"], "OK")
        self.assertEqual(wire["verification"], None)

    def test_traceability_block_uses_frontend_names(self) -> None:
        block = schemas.wire_payload(self._job())["traceability_map"][0]
        self.assertEqual(block["cobol_paragraph"], "2000-COMPUTE-INTEREST")
        self.assertEqual(block["cobol_lines"], [10, 14])
        self.assertEqual(block["python_lines"], [3, 5])
        self.assertEqual(block["fields"], ["ACCT-CALC-INT"])
        self.assertEqual(block["risk_flag"], "ROUNDING_RISK")
        self.assertEqual(block["review_status"], "APPROVED")
        self.assertTrue(block["requires_signoff"])

    def test_untested_branches_merge_risks_and_assumptions(self) -> None:
        untested = schemas.wire_payload(self._job())["untested_branches"]
        self.assertEqual(len(untested), 2)
        self.assertEqual(untested[0]["cobol_paragraph"], "2000-COMPUTE-INTEREST")
        self.assertEqual(untested[1]["cobol_paragraph"], "UNVERIFIED-ASSUMPTION")
        self.assertIn("BYTE 88", untested[1]["reason"])

    def test_telemetry_exposes_token_aliases(self) -> None:
        telemetry = schemas.wire_payload(self._job())["telemetry"]
        self.assertEqual(telemetry["tokens"], 15)
        self.assertEqual(telemetry["tokens_in"], 10)
        self.assertEqual(telemetry["tokens_out"], 5)


class ArtifactRouteTests(unittest.TestCase):
    """``GET /api/jobs/{job_id}/artifacts/{filename}`` serves the raw receipts."""

    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.old_tmp = os.environ.get("VERICORE_TMP")
        os.environ["VERICORE_TMP"] = self.tmp.name
        self.addCleanup(self._restore_tmp)

    def _restore_tmp(self) -> None:
        if self.old_tmp is None:
            os.environ.pop("VERICORE_TMP", None)
        else:
            os.environ["VERICORE_TMP"] = self.old_tmp

    def _write(self, job_id: str, filename: str, text: str) -> Path:
        directory = Path(self.tmp.name) / f"vericore_{job_id}" / "artifacts"
        directory.mkdir(parents=True, exist_ok=True)
        path = directory / filename
        path.write_text(text, encoding="utf-8")
        return path

    def test_serves_both_receipts_as_attachments(self) -> None:
        job_id = "abc123"
        self._write(job_id, "diff.csv", "record_index,kind\n0,value_mismatch\n")
        self._write(job_id, "diff.json", '{"status": "BYTE_DRIFT"}')

        with mock.patch.object(main, "_job_row", return_value={"job_id": job_id}), \
             mock.patch.object(main.database, "get_latest_verification", return_value=None):
            csv_response = main.artifact(job_id, "diff.csv")
            json_response = main.artifact(job_id, "diff.json")

        self.assertIsInstance(csv_response, FileResponse)
        self.assertIsInstance(json_response, FileResponse)
        self.assertEqual(csv_response.media_type, "text/csv")
        self.assertEqual(json_response.media_type, "application/json")
        self.assertIn(
            f"vericore_{job_id}_diff.csv",
            csv_response.headers["content-disposition"],
        )

    def test_prefers_the_path_recorded_with_the_verification(self) -> None:
        stored = Path(self.tmp.name) / "recorded" / "diff.csv"
        stored.parent.mkdir(parents=True, exist_ok=True)
        stored.write_text("from-report\n", encoding="utf-8")
        run = {"report": {"verification": {"artifacts": {"diff_csv": str(stored)}}}}

        with mock.patch.object(main.database, "get_latest_verification", return_value=run):
            self.assertEqual(main._artifact_path("abc123", "diff.csv"), stored)

    def test_rejects_unlisted_names_and_unsafe_ids(self) -> None:
        self.assertIsNone(main._artifact_path("abc123", "../../etc/passwd"))
        self.assertIsNone(main._artifact_path("abc123", "output.dat"))
        self.assertIsNone(main._artifact_path("../escape", "diff.csv"))

    def test_unknown_filename_404s_with_the_available_list(self) -> None:
        with mock.patch.object(main, "_job_row", return_value={"job_id": "abc123"}):
            response = main.artifact("abc123", "output.dat")

        self.assertEqual(response.status_code, 404)
        error = json.loads(response.body)["error"]
        self.assertIn("Available artifacts", error["detail"])

    def test_unknown_job_404s(self) -> None:
        with mock.patch.object(main, "_job_row", return_value=None):
            response = main.artifact("does-not-exist", "diff.csv")

        self.assertEqual(response.status_code, 404)
        self.assertEqual(json.loads(response.body)["error"]["kind"], "NOT_FOUND")

    def test_missing_sandbox_file_404s_with_a_rerun_hint(self) -> None:
        with mock.patch.object(main, "_job_row", return_value={"job_id": "gone123"}), \
             mock.patch.object(main.database, "get_latest_verification", return_value=None):
            response = main.artifact("gone123", "diff.csv")

        self.assertEqual(response.status_code, 404)
        self.assertIn("Re-run verification", json.loads(response.body)["error"]["detail"])


class ReviewRequestTests(unittest.TestCase):
    def test_accepts_frontend_review_status(self) -> None:
        request = schemas.ReviewRequest.model_validate(
            {"block_id": "blk_2000", "review_status": "APPROVED"}
        )
        self.assertIs(request.resolved_decision, schemas.Decision.APPROVED)

    def test_accepts_contract_decision(self) -> None:
        request = schemas.ReviewRequest.model_validate(
            {"block_id": "blk_2000", "decision": "REJECTED"}
        )
        self.assertIs(request.resolved_decision, schemas.Decision.REJECTED)

    def test_requires_one_of_the_two_spellings(self) -> None:
        with self.assertRaises(ValueError):
            schemas.ReviewRequest.model_validate({"block_id": "blk_2000"})


class ErrorEnvelopeTests(unittest.TestCase):
    def test_flat_errors_array_mirrors_the_frozen_error_object(self) -> None:
        response = main._error_response(
            400,
            "INPUT_INVALID",
            ".dat width mismatch",
            detail="expected 350 bytes",
            stage="input",
            job_id="job_abc",
        )
        payload = json.loads(response.body)
        self.assertEqual(payload["error"]["kind"], "INPUT_INVALID")
        self.assertEqual(payload["errors"], [payload["error"]])
        self.assertEqual(payload["job_id"], "job_abc")


@unittest.skipUnless(HAS_MANIFEST, "samples/manifest.json not present")
class WarmCacheTests(unittest.TestCase):
    def test_manifest_pairs_resolve_without_doubling_samples(self) -> None:
        pairs = warm_cache._sample_pairs()
        self.assertTrue(pairs)
        for cbl, dat in pairs:
            with self.subTest(cbl=cbl.name):
                self.assertEqual(cbl.suffix, ".cbl")
                self.assertTrue(cbl.is_file())
                self.assertTrue(dat.is_file())
                self.assertNotIn("samples/samples", cbl.as_posix())
                self.assertNotIn("samples/samples", dat.as_posix())

    def test_manifest_pair_count_matches_manifest(self) -> None:
        entries = warm_cache._manifest_entries() or []
        self.assertEqual(len(warm_cache._sample_pairs()), len(entries))


class BenchmarkPayloadTests(unittest.TestCase):
    def test_rows_match_the_ui_table_shape(self) -> None:
        payload = main.benchmark()
        if not payload["available"]:
            self.skipTest("benchmarks/results.json not present")
        rows = payload["rows"]
        self.assertTrue(rows)
        for row in rows:
            self.assertIn("metric", row)
            self.assertIn("baseline", row)
            self.assertIn("vericore", row)
        pct_rows = [row for row in rows if row.get("pct")]
        self.assertGreaterEqual(len(pct_rows), 3)
        for row in pct_rows:
            self.assertIsInstance(row["baseline"], float)
            self.assertIsInstance(row["vericore"], float)


class GeminiNormalisationTests(unittest.TestCase):
    """Large programs drift on derived fields; normalise instead of failing."""

    PYTHON = "from pathlib import Path\n\n\ndef main() -> None:\n    pass\n\n\nmain()\n"

    def _draft(self, **overrides) -> gemini_client._TranslationDraft:
        payload: dict = {
            "python_code": self.PYTHON,
            "traceability_map": [
                {
                    "block_id": "2000-COMPUTE-INTEREST",
                    "paragraph": "2000-COMPUTE-INTEREST",
                    "cobol_start_line": 1,
                    "cobol_end_line": 999,
                    "python_start_line": 1,
                    "python_end_line": 999,
                    "business_rule": "Round half up to two decimals",
                    "risk_flags": ["ROUNDING_RISK"],
                }
            ],
            "edge_case_inputs": [
                {
                    "case_id": "blank",
                    "description": "Blank record",
                    "record_hex": "20" * 4,
                    "expected_behavior": "Copied through unchanged",
                }
            ],
            "unverified_assumptions": [],
        }
        payload.update(overrides)
        return gemini_client._TranslationDraft.model_validate(payload)

    def test_derived_field_drift_is_not_a_hard_failure(self) -> None:
        self.assertEqual(gemini_client._validate_draft(self._draft(), 350, 350), [])

    def test_broken_python_is_still_rejected(self) -> None:
        issues = gemini_client._validate_draft(
            self._draft(python_code="def broken(:\n"), 350, 350
        )
        self.assertTrue(any("does not compile" in issue for issue in issues))

    def test_ranges_are_clamped_and_short_hex_is_padded(self) -> None:
        block = gemini_client._to_translation(
            self._draft(), {"fields": []}, input_width=350, cobol_line_count=10
        )
        entry = block.traceability_map[0]
        self.assertEqual((entry.cobol_start_line, entry.cobol_end_line), (1, 10))
        self.assertEqual(entry.python_end_line, len(self.PYTHON.splitlines()))
        record = block.edge_case_inputs[0]
        self.assertEqual(len(record.record_hex), 350 * 2)
        self.assertTrue(record.record_hex.startswith("20202020"))
        self.assertTrue(record.record_hex.endswith("20"))

    def test_overlong_hex_is_truncated(self) -> None:
        draft = self._draft(
            edge_case_inputs=[
                {
                    "case_id": "long",
                    "description": "Too many bytes",
                    "record_hex": "41" * 400,
                    "expected_behavior": "Truncated to 350 bytes",
                }
            ]
        )
        block = gemini_client._to_translation(
            draft, {"fields": []}, input_width=350, cobol_line_count=10
        )
        self.assertEqual(len(block.edge_case_inputs[0].record_hex), 350 * 2)

    def test_timeouts_skip_the_retry_budget(self) -> None:
        deadline = RuntimeError("504 DEADLINE_EXCEEDED")
        self.assertTrue(gemini_client._is_retryable(deadline))
        self.assertTrue(gemini_client._is_timeout(deadline))
        self.assertFalse(gemini_client._is_timeout(RuntimeError("429 RESOURCE_EXHAUSTED")))


class SourceDisplayNameTests(unittest.TestCase):
    def test_uploaded_name_wins_over_sandbox_name(self) -> None:
        fake = SimpleNamespace(filename="C:\\work\\CBACT04C.cbl")
        self.assertEqual(main._source_display_name(fake, "CBACT04C"), "CBACT04C.cbl")

    def test_samples_use_module_name(self) -> None:
        self.assertEqual(main._source_display_name(None, "CBTRN02C"), "CBTRN02C.cbl")

    def test_pipeline_layout_keeps_display_name(self) -> None:
        re_parsed = {"record_name": "ACCT-RECORD", "source_file": "source.cbl"}
        stored = {"record_name": "ACCT-RECORD", "source_file": "CBACT04C.cbl"}
        merged = main._with_display_source(re_parsed, stored)
        self.assertEqual(merged["source_file"], "CBACT04C.cbl")
        self.assertEqual(merged["record_name"], "ACCT-RECORD")

    def test_missing_stored_layout_is_left_alone(self) -> None:
        re_parsed = {"record_name": "X", "source_file": "source.cbl"}
        self.assertIs(main._with_display_source(re_parsed, None), re_parsed)


if __name__ == "__main__":
    unittest.main()
