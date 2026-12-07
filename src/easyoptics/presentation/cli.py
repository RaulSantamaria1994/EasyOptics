"""Command-line interface for corpus ingestion (presentation layer)."""

import argparse
import sys
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import TextIO

from easyoptics.application.ingestion import IngestCommandResult, IngestCorpusUseCase
from easyoptics.application.validation import (
    ValidateCommandResult,
    ValidateStagingUseCase,
)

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

    validate_parser = subparsers.add_parser(
        "validate",
        help="Run automatic quality checks on staging versions and promote valid ones.",
    )
    validate_parser.add_argument(
        "--manifest",
        type=Path,
        default=DEFAULT_MANIFEST_PATH,
        help="Path to sources.manifest.yaml (default: data/sources.manifest.yaml).",
    )
    validate_parser.add_argument(
        "--source-id",
        type=str,
        default=None,
        help="Optional source ID to validate only matching staging versions.",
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


def _write_validate_report(
    result: ValidateCommandResult,
    *,
    stdout: TextIO,
    stderr: TextIO,
) -> None:
    for item in result.outcomes:
        if item.status == "validated":
            stdout.write(
                f"[validated] {item.source_id} "
                f"(version={item.document_version_id}, chunks={item.chunks_checked})\n"
            )
            continue
        stdout.write(
            f"[failed] {item.source_id} "
            f"(version={item.document_version_id}, chunks={item.chunks_checked}, "
            f"failures={len(item.failures)})\n"
        )
        for failure in item.failures:
            chunk_info = (
                f" chunk={failure.chunk_id}" if failure.chunk_id is not None else ""
            )
            stderr.write(
                f"FAILED [{item.source_id} v{item.document_version_id}{chunk_info}] "
                f"{failure.check}: {failure.message}\n"
            )

    stdout.write(
        f"Summary: validated={result.validated_count}, failed={result.failed_count}\n"
    )


def execute_cli(
    argv: Sequence[str] | None,
    *,
    ingest_use_case: IngestCorpusUseCase | Callable[[], IngestCorpusUseCase],
    validate_use_case: (
        ValidateStagingUseCase | Callable[[], ValidateStagingUseCase] | None
    ) = None,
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

    if args.command == "validate":
        if validate_use_case is None:
            err.write("ERROR: validate command is not configured.\n")
            return 2
        val_use_case = (
            validate_use_case() if callable(validate_use_case) else validate_use_case
        )
        try:
            val_result = val_use_case.execute(
                manifest_path=args.manifest,
                source_id=args.source_id,
            )
        except (FileNotFoundError, ValueError) as exc:
            err.write(f"ERROR: {exc}\n")
            return 1
        _write_validate_report(val_result, stdout=out, stderr=err)
        return 1 if val_result.has_failures else 0

    return 2
