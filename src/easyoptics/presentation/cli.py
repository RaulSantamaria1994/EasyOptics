"""Command-line interface for corpus ingestion (presentation layer)."""

import argparse
import sys
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import TextIO

from easyoptics.application.ingestion import IngestCommandResult, IngestCorpusUseCase

DEFAULT_DATA_DIR = Path("data")
DEFAULT_MANIFEST_PATH = DEFAULT_DATA_DIR / "sources.manifest.yaml"


def build_parser() -> argparse.ArgumentParser:
    """Build the argument parser for `easyoptics-ingest`."""
    parser = argparse.ArgumentParser(
        prog="easyoptics-ingest",
        description="Incremental corpus ingestion CLI for EasyOptics.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    ingest_parser = subparsers.add_parser(
        "ingest",
        help="Validate manifest and ingest new or changed PDF sources into staging.",
    )
    ingest_parser.add_argument(
        "--data-dir",
        type=Path,
        default=DEFAULT_DATA_DIR,
        help="Directory containing local source PDFs (default: data).",
    )
    ingest_parser.add_argument(
        "--manifest",
        type=Path,
        default=DEFAULT_MANIFEST_PATH,
        help="Path to sources.manifest.yaml (default: data/sources.manifest.yaml).",
    )
    return parser


def _write_ingest_report(
    result: IngestCommandResult,
    *,
    stdout: TextIO,
    stderr: TextIO,
) -> None:
    for item in result.outcomes:
        extra = ""
        if item.embeddings_generated or item.embeddings_reused:
            extra = (
                f", embeddings_generated={item.embeddings_generated}, "
                f"embeddings_reused={item.embeddings_reused}"
            )
        stdout.write(
            f"[{item.status}] {item.source_id} "
            f"(version={item.document_version_id}, chunks={item.chunk_count}{extra})\n"
        )
        for warning in item.warnings:
            stderr.write(f"WARNING [{item.source_id}]: {warning}\n")

    for catalog_id in result.skipped_catalogs:
        stdout.write(f"[skipped-catalog] {catalog_id} (catalogs are handled in F6)\n")

    for rejection in result.rejected:
        stderr.write(
            f"REJECTED [{rejection.reason}] {rejection.source_id} "
            f"({rejection.file_path}): {rejection.message}\n"
        )

    stdout.write(
        f"Summary: ingested={result.ingested_count}, "
        f"skipped={result.skipped_count}, "
        f"rejected={len(result.rejected)}\n"
    )


def execute_cli(
    argv: Sequence[str] | None,
    *,
    ingest_use_case: IngestCorpusUseCase | Callable[[], IngestCorpusUseCase],
    stdout: TextIO | None = None,
    stderr: TextIO | None = None,
) -> int:
    """Parse CLI arguments, dispatch the command, and return the exit code."""
    out = stdout if stdout is not None else sys.stdout
    err = stderr if stderr is not None else sys.stderr
    args = build_parser().parse_args(list(argv) if argv is not None else None)

    if args.command == "ingest":
        use_case = ingest_use_case() if callable(ingest_use_case) else ingest_use_case
        try:
            result = use_case.execute(
                data_dir=args.data_dir,
                manifest_path=args.manifest,
            )
        except (FileNotFoundError, ValueError) as exc:
            err.write(f"ERROR: {exc}\n")
            return 1
        _write_ingest_report(result, stdout=out, stderr=err)
        return 1 if result.has_rejections else 0

    return 2
