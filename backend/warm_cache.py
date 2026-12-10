"""Pre-warm VERICORE's Gemini translation cache for demo programs.

A cold Gemini translation takes 60-180 seconds; a cache hit serves the same
script in about a second. Run this once before the demo so stage runs are
instant. The cache key is computed exactly like ``POST /api/modernize``, so a
job created later through the API hits the warm entry.

Usage (from the repository root, venv active)::

    python -m backend.warm_cache tests/fixtures/minimal.cbl
    python -m backend.warm_cache examples/rounding
    python -m backend.warm_cache --pair examples/rounding/INTEREST.cbl examples/rounding/input.dat
    python -m backend.warm_cache --samples
    python -m backend.warm_cache --force examples/rounding/INTEREST.cbl

Each positional target is a ``.cbl`` file or a directory containing them. Input
data is auto-discovered as ``input.dat`` next to the program, then
``<stem>.dat``, then ``data/input.dat``; use ``--pair CBL DAT`` otherwise.

By default every warmed translation is also run through the deterministic
pipeline (real GnuCOBOL vs. the generated Python) so a broken translation is
caught before the demo. Disable that with ``--no-verify``. The command exits
non-zero if anything failed to translate or failed verification.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import time
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

REPO_ROOT = Path(__file__).resolve().parent.parent

# ``gemini_client`` reads VERICORE_MODEL / retry settings at import time, so the
# .env file has to be loaded before the backend package is imported.
load_dotenv(Path(__file__).with_name(".env"))

from . import database, gemini_client, layout_parser, pipeline  # noqa: E402

SAMPLES_DIR = Path(
    os.getenv("VERICORE_SAMPLES_DIR") or (REPO_ROOT / "samples")
).resolve()


# --------------------------------------------------------------------------- #
# Input discovery (mirrors the helpers in backend/main.py)
# --------------------------------------------------------------------------- #


def _parse_layouts(cbl_path: Path) -> tuple[Any, Any]:
    try:
        output_layout = layout_parser.parse_cobol(cbl_path, assign_contains="output")
    except layout_parser.LayoutError:
        output_layout = layout_parser.parse_cobol(cbl_path)
    try:
        input_layout = layout_parser.parse_cobol(cbl_path, assign_contains="input")
    except layout_parser.LayoutError:
        input_layout = output_layout
    return output_layout, input_layout


def _sample_records(dat_path: Path, limit: int = 3) -> list[str]:
    records: list[str] = []
    for chunk in dat_path.read_bytes().split(b"\n"):
        if not chunk:
            continue
        records.append(chunk.decode("ascii", errors="replace").rstrip("\r"))
        if len(records) >= limit:
            break
    return records


def _discover_dat(cbl: Path) -> Path | None:
    for candidate in (
        cbl.with_name("input.dat"),
        cbl.with_suffix(".dat"),
        cbl.parent / "data" / "input.dat",
        cbl.parent.parent / "input.dat",
    ):
        if candidate.is_file():
            return candidate
    return None


def _expand_targets(
    paths: list[str], pairs: list[list[str]]
) -> list[tuple[Path, Path]]:
    resolved: list[tuple[Path, Path]] = []

    for cbl_text, dat_text in pairs:
        cbl, dat = Path(cbl_text), Path(dat_text)
        if not cbl.is_file():
            raise SystemExit(f"--pair: COBOL file not found: {cbl}")
        if not dat.is_file():
            raise SystemExit(f"--pair: data file not found: {dat}")
        resolved.append((cbl, dat))

    for raw in paths:
        path = Path(raw)
        if path.is_dir():
            programs = sorted(path.glob("*.cbl")) or sorted(path.rglob("*.cbl"))
            if not programs:
                raise SystemExit(f"no .cbl files found under {path}")
            for cbl in programs:
                dat = _discover_dat(cbl)
                if dat is None:
                    print(f"skip {cbl}: no input .dat (use --pair)", file=sys.stderr)
                    continue
                resolved.append((cbl, dat))
        else:
            if not path.is_file():
                raise SystemExit(f"COBOL file not found: {path}")
            dat = _discover_dat(path)
            if dat is None:
                raise SystemExit(
                    f"{path}: no input .dat found next to it; use "
                    f"--pair {path} DATA"
                )
            resolved.append((path, dat))

    # De-duplicate while keeping the first occurrence order.
    seen: set[tuple[str, str]] = set()
    unique: list[tuple[Path, Path]] = []
    for cbl, dat in resolved:
        marker = (str(cbl.resolve()), str(dat.resolve()))
        if marker in seen:
            continue
        seen.add(marker)
        unique.append((cbl, dat))
    return unique


def _manifest_entries() -> list[dict] | None:
    for filename in ("manifest.json", "samples.json"):
        path = SAMPLES_DIR / filename
        if not path.is_file():
            continue
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if isinstance(payload, dict):
            payload = payload.get("samples")
        if isinstance(payload, list):
            return [item for item in payload if isinstance(item, dict)]
    return None


def _candidate_paths(name: str) -> list[Path]:
    """Manifest paths are repo-root relative; accept samples-relative too."""

    raw = Path(str(name))
    if raw.is_absolute():
        return [raw]
    return [REPO_ROOT / raw, SAMPLES_DIR / raw]


def _locate(name: str) -> Path | None:
    return next((path for path in _candidate_paths(name) if path.is_file()), None)


def _sample_pairs() -> list[tuple[Path, Path]]:
    if not SAMPLES_DIR.is_dir():
        raise SystemExit(
            f"samples directory not found: {SAMPLES_DIR} "
            f"(set VERICORE_SAMPLES_DIR or drop the corpus there)"
        )

    pairs: list[tuple[Path, Path]] = []
    for entry in _manifest_entries() or []:
        cbl_name = entry.get("cbl") or entry.get("cbl_path") or entry.get("program")
        dat_name = entry.get("dat") or entry.get("dat_path") or entry.get("input")
        if not cbl_name or not dat_name:
            continue
        cbl = _locate(str(cbl_name))
        dat = _locate(str(dat_name))
        if cbl is not None and dat is not None:
            pairs.append((cbl, dat))

    if not pairs:
        for cbl in sorted(SAMPLES_DIR.rglob("*.cbl")):
            dat = _discover_dat(cbl)
            if dat is not None:
                pairs.append((cbl, dat))
    return pairs


# --------------------------------------------------------------------------- #
# Warming
# --------------------------------------------------------------------------- #


def _verify(cbl: Path, dat: Path, python_code: str) -> dict:
    job_id = "warm-" + hashlib.sha256(str(cbl).encode("utf-8")).hexdigest()[:8]
    verdict = pipeline.verify_job(job_id, cbl, dat, python_code)
    verification = verdict.get("verification") or {}
    errors = []
    for error in verdict.get("errors") or []:
        if isinstance(error, dict):
            errors.append(error.get("message") or json.dumps(error))
        else:
            errors.append(str(error))
    return {
        "status": verdict.get("status"),
        "record_parity_pct": verification.get("record_parity_pct"),
        "field_parity_pct": verification.get("field_parity_pct"),
        "diff_counts": verification.get("diff_counts"),
        "errors": errors,
    }


def _warm_one(
    cbl: Path,
    dat: Path,
    *,
    force: bool,
    verify: bool,
    dry_run: bool,
) -> dict:
    source = cbl.read_text(encoding="utf-8", errors="replace")
    output_layout, input_layout = _parse_layouts(cbl)
    output_dict = output_layout.to_dict()
    input_dict = input_layout.to_dict()
    cache_key = gemini_client.build_cache_key(source, output_dict, input_dict)

    record: dict = {
        "module": cbl.stem.upper(),
        "cbl": str(cbl),
        "dat": str(dat),
        "cache_key": cache_key,
        "status": "dry-run",
        "cache_hit": False,
        "model": None,
        "latency_ms": 0,
        "verification": None,
        "error": None,
    }

    if dry_run:
        record["cache_hit"] = database.cache_get(cache_key) is not None
        return record

    started = time.monotonic()
    try:
        result = gemini_client.translate(
            cobol_source=source,
            filename=cbl.name,
            output_layout=output_dict,
            input_layout=input_dict,
            sample_records=_sample_records(dat),
            # ``use_cache=False`` both skips the read and suppresses the write,
            # so a forced run writes the fresh translation back explicitly.
            use_cache=not force,
        )
    except gemini_client.GeminiError as exc:
        record["status"] = "error"
        record["error"] = f"{exc.kind}: {exc.message}"
        record["latency_ms"] = int((time.monotonic() - started) * 1000)
        return record

    if force:
        database.cache_put(
            cache_key,
            model=result.telemetry.model,
            prompt_version=result.telemetry.prompt_version,
            translation=result.translation.model_dump(mode="json"),
            telemetry=result.telemetry.model_dump(mode="json"),
        )

    record["cache_hit"] = result.telemetry.cache_hit
    record["model"] = result.telemetry.model
    record["latency_ms"] = result.telemetry.latency_ms
    record["status"] = "cached" if result.telemetry.cache_hit else "translated"

    if verify:
        verdict = _verify(cbl, dat, result.translation.python_code)
        record["verification"] = verdict
        record["status"] = str(verdict.get("status") or "FAILED")

    return record


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #


def _print_report(records: list[dict]) -> None:
    header = f"{'MODULE':<14}{'CACHE':<8}{'MODEL':<20}{'TIME':>8}  {'PARITY':>8}  RESULT"
    print(header)
    print("-" * len(header))
    for record in records:
        cache = "hit" if record["cache_hit"] else "--"
        model = record["model"] or "-"
        seconds = record["latency_ms"] / 1000 if record["latency_ms"] else 0.0
        verification = record.get("verification") or {}
        parity = verification.get("record_parity_pct")
        parity_text = f"{parity:.1f}%" if isinstance(parity, (int, float)) else "-"
        result = record["status"]
        if record.get("error"):
            result = record["error"]
        print(
            f"{record['module']:<14}{cache:<8}{model:<20}"
            f"{seconds:>7.1f}s  {parity_text:>8}  {result}"
        )
        for error in verification.get("errors") or []:
            print(f"    ! {error}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m backend.warm_cache",
        description="Translate demo COBOL once so later API calls hit the cache.",
    )
    parser.add_argument(
        "paths",
        nargs="*",
        help=".cbl files or directories (input .dat is auto-discovered)",
    )
    parser.add_argument(
        "--pair",
        nargs=2,
        action="append",
        default=[],
        metavar=("CBL", "DAT"),
        help="explicit COBOL/data pair; may be repeated",
    )
    parser.add_argument(
        "--samples",
        action="store_true",
        help="warm every program in the samples directory",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="regenerate even when a cached translation exists",
    )
    parser.add_argument(
        "--no-verify",
        dest="verify",
        action="store_false",
        help="skip the GnuCOBOL vs Python parity check",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="report cache state without calling Gemini",
    )
    parser.add_argument(
        "--allow-fake",
        action="store_true",
        help="allow warming with VERICORE_FAKE_GEMINI=1 (not useful for demos)",
    )
    parser.add_argument(
        "--json",
        dest="json_path",
        metavar="PATH",
        help="write the report as JSON to PATH",
    )
    parser.set_defaults(verify=True)
    args = parser.parse_args(argv)

    if gemini_client.FAKE_MODE and not args.allow_fake and not args.dry_run:
        print(
            "VERICORE_FAKE_GEMINI is on; refusing to warm the cache with fake "
            "translations.\nUnset it (or set it to 0) before running this, or "
            "pass --allow-fake to override.",
            file=sys.stderr,
        )
        return 2

    pairs = _expand_targets(args.paths, args.pair)
    if args.samples:
        pairs.extend(_sample_pairs())
    # --samples may duplicate an explicit path.
    seen: set[tuple[str, str]] = set()
    unique_pairs: list[tuple[Path, Path]] = []
    for cbl, dat in pairs:
        marker = (str(cbl.resolve()), str(dat.resolve()))
        if marker in seen:
            continue
        seen.add(marker)
        unique_pairs.append((cbl, dat))

    if not unique_pairs:
        parser.print_help()
        print(
            "\nNo targets given. Pass a .cbl/directory, --pair, or --samples.",
            file=sys.stderr,
        )
        return 2

    database.init_db()
    print(
        f"warming {len(unique_pairs)} target(s) | model={gemini_client.MODEL} "
        f"| fallbacks={','.join(gemini_client.FALLBACK_MODELS) or '-'} "
        f"| cache={'dry-run' if args.dry_run else 'on'}\n"
    )

    records = [
        _warm_one(
            cbl,
            dat,
            force=args.force,
            verify=args.verify,
            dry_run=args.dry_run,
        )
        for cbl, dat in unique_pairs
    ]
    _print_report(records)

    if args.json_path:
        Path(args.json_path).write_text(
            json.dumps(records, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        print(f"\nreport written to {args.json_path}")

    failed = [
        record
        for record in records
        if record["status"] in {"error", "FAILED", "ERROR"}
        or (args.verify and record["status"] not in {"OK", "dry-run"})
    ]
    if failed:
        print(f"\n{len(failed)} target(s) need attention.", file=sys.stderr)
        return 1
    if args.dry_run:
        print("\nall targets resolvable (no Gemini calls made).")
    else:
        print("\nall targets warm and verified.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
