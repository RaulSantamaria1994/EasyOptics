"""Command-line interface for corpus ingestion (presentation layer)."""

import argparse
import sys
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import TextIO

from easyoptics.application.embeddings import (
    EmbedCorpusCommandResult,
    EmbedExistingCorpusUseCase,
)
from easyoptics.application.ingestion import IngestCommandResult, IngestCorpusUseCase
from easyoptics.application.publication import (
    ListValidatedResult,
    PublicationCommandResult,
    PublishCorpusUseCase,
    ReviewCorpusUseCase,
)
from easyoptics.application.repaging import RepageCommandResult, RepageCorpusUseCase
from easyoptics.application.retirement import (
    NonCommercialReportResult,
    NonCommercialReportUseCase,
    RetireCommandResult,
    RetireSourceUseCase,
)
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
    ingest_parser.add_argument(
        "--embedding-model",
        type=str,
        default=None,
        help="Optional local Ollama embedding model name (overrides env).",
    )
    ingest_parser.add_argument(
        "--embedding-version",
        type=str,
        default=None,
        help="Optional embedding model version tag or digest.",
    )
    ingest_parser.add_argument(
        "--embedding-dimensions",
        type=int,
        default=None,
        help="Optional embedding vector dimensionality.",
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

    review_parser = subparsers.add_parser(
        "review",
        help="List validated versions or mark validated versions as reviewed.",
    )
    review_parser.add_argument(
        "--list",
        action="store_true",
        help="List document versions currently in validated status.",
    )
    review_parser.add_argument(
        "--version-id",
        type=int,
        default=None,
        help="Document version ID to mark as reviewed.",
    )
    review_parser.add_argument(
        "--source-id",
        type=str,
        default=None,
        help="Source ID to filter --list or approve its validated versions.",
    )

    publish_parser = subparsers.add_parser(
        "publish",
        help="Publish reviewed document versions (unreviewed versions are rejected).",
    )
    publish_target = publish_parser.add_mutually_exclusive_group(required=True)
    publish_target.add_argument(
        "--version-id",
        type=int,
        default=None,
        help="Document version ID to publish.",
    )
    publish_target.add_argument(
        "--source-id",
        type=str,
        default=None,
        help="Source ID whose reviewed version(s) should be published.",
    )

    retire_parser = subparsers.add_parser(
        "retire",
        help="Retire a source and its versions/chunks without deleting records.",
    )
    retire_parser.add_argument(
        "--source-id",
        type=str,
        required=True,
        help="Source ID to mark as retired.",
    )

    repage_parser = subparsers.add_parser(
        "repage",
        help="Recompute the pages of chunks already loaded, without changing text.",
    )
    repage_parser.add_argument(
        "--data-dir",
        type=Path,
        default=DEFAULT_DATA_DIR,
        help="Directory containing local source PDFs (default: data).",
    )
    repage_parser.add_argument(
        "--manifest",
        type=Path,
        default=DEFAULT_MANIFEST_PATH,
        help="Path to sources.manifest.yaml (default: data/sources.manifest.yaml).",
    )

    subparsers.add_parser(
        "non-commercial",
        help="List non_commercial=true sources with published content (CMP-019).",
    )

    embed_parser = subparsers.add_parser(
        "embed",
        help="Generate or reuse embeddings for already-ingested document versions.",
    )
    embed_parser.add_argument(
        "--model",
        type=str,
        default=None,
        help="Local Ollama embedding model name (or set EASYOPTICS_EMBEDDING_MODEL).",
    )
    embed_parser.add_argument(
        "--version",
        type=str,
        default=None,
        help="Optional embedding model version (resolved from Ollama if omitted).",
    )
    embed_parser.add_argument(
        "--dimensions",
        type=int,
        default=None,
        help="Optional vector dimensionality (probed from Ollama if omitted).",
    )
    embed_parser.add_argument(
        "--source-id",
        type=str,
        default=None,
        help="Optional source ID to embed only matching document versions.",
    )
    embed_parser.add_argument(
        "--status",
        action="append",
        choices=("staging", "validated", "reviewed", "published"),
        default=None,
        help="Optional document_version status filter (repeatable).",
    )
    embed_parser.add_argument(
        "--activate",
        action="store_true",
        help="Mark this embedding model as active and retire any previous active one.",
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


def _write_validated_list(
    result: ListValidatedResult,
    *,
    stdout: TextIO,
) -> None:
    for item in result.versions:
        market = item.market or "-"
        validated_at = item.validated_at or "-"
        stdout.write(
            f"[validated] version={item.document_version_id} source={item.source_id} "
            f"kind={item.source_kind} lang={item.language} market={market} "
            f"chunks={item.chunk_count} validated_at={validated_at} "
            f"title={item.title!r}\n"
        )
    stdout.write(f"Total validated: {len(result.versions)}\n")


def _write_publication_report(
    result: PublicationCommandResult,
    *,
    stdout: TextIO,
    stderr: TextIO,
) -> None:
    if result.missing_source_id is not None:
        expected = "validated" if result.action == "review" else "reviewed"
        stderr.write(
            f"ERROR: no {expected} document_version found for source "
            f"'{result.missing_source_id}'.\n"
        )

    for item in result.outcomes:
        if item.succeeded:
            retired_note = (
                f", retired_previous={list(item.retired_previous_version_ids)}"
                if item.retired_previous_version_ids
                else ""
            )
            stdout.write(
                f"[{item.new_status}] {item.source_id} "
                f"(version={item.document_version_id}, chunks={item.chunks_updated}"
                f"{retired_note})\n"
            )
            continue
        source_label = item.source_id or "<unknown>"
        reason = item.failure_reason or "rejected"
        stderr.write(
            f"REJECTED [{reason}] {source_label} (version={item.document_version_id}): "
            f"{item.message}\n"
        )

    stdout.write(
        f"Summary ({result.action}): updated={result.updated_count}, "
        f"failed={result.failed_count}\n"
    )


def _write_retire_report(
    result: RetireCommandResult,
    *,
    stdout: TextIO,
    stderr: TextIO,
) -> None:
    if not result.found:
        stderr.write(f"ERROR: source '{result.source_id}' was not found.\n")
        return
    stdout.write(
        f"[retired] {result.source_id} "
        f"(versions_retired={result.versions_retired}, "
        f"chunks_retired={result.chunks_retired}, "
        f"already_retired_versions={result.already_retired_versions})\n"
    )


def _write_non_commercial_report(
    result: NonCommercialReportResult,
    *,
    stdout: TextIO,
) -> None:
    for item in result.sources:
        perm_label = f"yes ({item.permission_ref})" if item.has_permission else "no"
        stdout.write(
            f"[non-commercial] {item.source_id} "
            f"(license={item.license}, permission_ref={perm_label}, "
            f"published_versions={item.published_versions}, "
            f"published_chunks={item.published_chunks}, title={item.title!r})\n"
        )
    stdout.write(
        f"Summary (non-commercial): total={result.total_count}, "
        f"with_permission={result.with_permission_count}, "
        f"without_permission={result.without_permission_count}\n"
    )


def _write_embed_report(
    result: EmbedCorpusCommandResult,
    *,
    stdout: TextIO,
) -> None:
    for item in result.outcomes:
        stdout.write(
            f"[embedded] {item.source_id} (version={item.document_version_id}, "
            f"generated={item.generated_count}, reused={item.reused_count})\n"
        )
    stdout.write(
        f"Summary (embed): model={result.model_provider}/{result.model_name}:"
        f"{result.model_version} (id={result.model_id}, "
        f"dims={result.model_dimensions}, "
        f"activated={result.activated}), versions={result.versions_processed}, "
        f"generated={result.total_generated}, reused={result.total_reused}\n"
    )


def _write_repage_report(result: RepageCommandResult, *, stdout: TextIO) -> None:
    for item in result.outcomes:
        line = f"[{item.status.value}] {item.source_id}"
        if item.document_version_id is not None:
            line += (
                f" (version={item.document_version_id}, chunks={item.chunk_count}, "
                f"pages_changed={item.changed_count})"
            )
        if item.detail:
            line += f": {item.detail}"
        stdout.write(line + "\n")
    stdout.write(
        f"Summary: versions={len(result.outcomes)}, "
        f"pages_changed={result.changed_count}, "
        f"mismatches={result.mismatch_count}\n"
    )


def execute_cli(
    argv: Sequence[str] | None,
    *,
    ingest_use_case: IngestCorpusUseCase | Callable[[], IngestCorpusUseCase],
    ingest_with_model_factory: (
        Callable[[str | None, str | None, int | None], IngestCorpusUseCase] | None
    ) = None,
    embed_use_case: (
        EmbedExistingCorpusUseCase
        | Callable[[str | None, str | None, int | None], EmbedExistingCorpusUseCase]
        | None
    ) = None,
    validate_use_case: (
        ValidateStagingUseCase | Callable[[], ValidateStagingUseCase] | None
    ) = None,
    review_use_case: (
        ReviewCorpusUseCase | Callable[[], ReviewCorpusUseCase] | None
    ) = None,
    publish_use_case: (
        PublishCorpusUseCase | Callable[[], PublishCorpusUseCase] | None
    ) = None,
    retire_use_case: (
        RetireSourceUseCase | Callable[[], RetireSourceUseCase] | None
    ) = None,
    non_commercial_use_case: (
        NonCommercialReportUseCase | Callable[[], NonCommercialReportUseCase] | None
    ) = None,
    repage_use_case: (
        RepageCorpusUseCase | Callable[[], RepageCorpusUseCase] | None
    ) = None,
    stdout: TextIO | None = None,
    stderr: TextIO | None = None,
) -> int:
    """Parse CLI arguments, dispatch the command, and return the exit code."""
    out = stdout if stdout is not None else sys.stdout
    err = stderr if stderr is not None else sys.stderr
    args = build_parser().parse_args(list(argv) if argv is not None else None)

    if args.command == "ingest":
        has_model_overrides = (
            args.embedding_model is not None
            or args.embedding_version is not None
            or args.embedding_dimensions is not None
        )
        if has_model_overrides and ingest_with_model_factory is not None:
            use_case = ingest_with_model_factory(
                args.embedding_model,
                args.embedding_version,
                args.embedding_dimensions,
            )
        else:
            use_case = (
                ingest_use_case() if callable(ingest_use_case) else ingest_use_case
            )
        try:
            result = use_case.execute(
                data_dir=args.data_dir,
                manifest_path=args.manifest,
            )
        except (FileNotFoundError, RuntimeError, ValueError) as exc:
            err.write(f"ERROR: {exc}\n")
            return 1
        _write_ingest_report(result, stdout=out, stderr=err)
        return 1 if result.has_rejections else 0

    if args.command == "embed":
        if embed_use_case is None:
            err.write("ERROR: embed command is not configured.\n")
            return 2
        try:
            emb_use_case = (
                embed_use_case(args.model, args.version, args.dimensions)
                if callable(embed_use_case)
                else embed_use_case
            )
            emb_result = emb_use_case.execute(
                source_id=args.source_id,
                statuses=args.status,
                activate=args.activate,
            )
        except (RuntimeError, ValueError) as exc:
            err.write(f"ERROR: {exc}\n")
            return 1
        _write_embed_report(emb_result, stdout=out)
        return 0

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

    if args.command == "review":
        if args.list and args.version_id is not None:
            err.write("ERROR: --list cannot be combined with --version-id.\n")
            return 2
        if not args.list and args.version_id is None and args.source_id is None:
            err.write("ERROR: specify --list, --version-id, or --source-id.\n")
            return 2
        if review_use_case is None:
            err.write("ERROR: review command is not configured.\n")
            return 2
        rev_use_case = (
            review_use_case() if callable(review_use_case) else review_use_case
        )
        if args.list:
            listed = rev_use_case.list_validated(source_id=args.source_id)
            _write_validated_list(listed, stdout=out)
            return 0
        try:
            rev_result = rev_use_case.approve(
                version_id=args.version_id,
                source_id=args.source_id,
            )
        except ValueError as exc:
            err.write(f"ERROR: {exc}\n")
            return 1
        _write_publication_report(rev_result, stdout=out, stderr=err)
        return 1 if rev_result.has_failures else 0

    if args.command == "publish":
        if publish_use_case is None:
            err.write("ERROR: publish command is not configured.\n")
            return 2
        pub_use_case = (
            publish_use_case() if callable(publish_use_case) else publish_use_case
        )
        try:
            pub_result = pub_use_case.publish(
                version_id=args.version_id,
                source_id=args.source_id,
            )
        except ValueError as exc:
            err.write(f"ERROR: {exc}\n")
            return 1
        _write_publication_report(pub_result, stdout=out, stderr=err)
        return 1 if pub_result.has_failures else 0

    if args.command == "retire":
        if retire_use_case is None:
            err.write("ERROR: retire command is not configured.\n")
            return 2
        ret_use_case = (
            retire_use_case() if callable(retire_use_case) else retire_use_case
        )
        try:
            ret_result = ret_use_case.execute(source_id=args.source_id)
        except ValueError as exc:
            err.write(f"ERROR: {exc}\n")
            return 1
        _write_retire_report(ret_result, stdout=out, stderr=err)
        return 0 if ret_result.found else 1

    if args.command == "repage":
        if repage_use_case is None:
            err.write("ERROR: repage command is not configured.\n")
            return 2
        rp_use_case = (
            repage_use_case() if callable(repage_use_case) else repage_use_case
        )
        rp_result = rp_use_case.execute(
            data_dir=args.data_dir, manifest_path=args.manifest
        )
        _write_repage_report(rp_result, stdout=out)
        return 1 if rp_result.has_mismatches else 0

    if args.command == "non-commercial":
        if non_commercial_use_case is None:
            err.write("ERROR: non-commercial command is not configured.\n")
            return 2
        nc_use_case = (
            non_commercial_use_case()
            if callable(non_commercial_use_case)
            else non_commercial_use_case
        )
        nc_result = nc_use_case.execute()
        _write_non_commercial_report(nc_result, stdout=out)
        return 0

    return 2
