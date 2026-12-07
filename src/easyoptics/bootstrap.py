"""Composition root: wires ports to their adapters (see docs/ARCHITECTURE.md).

Configuration is read from the environment only (SEC-010).
"""

import os
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

import uvicorn
from sqlalchemy import URL, Engine, create_engine, make_url

from easyoptics.application.embeddings import EmbedDocumentVersionUseCase
from easyoptics.application.evaluation import (
    RunEvaluationCliUseCase,
    RunEvaluationUseCase,
    ValidateGoldenDatasetUseCase,
)
from easyoptics.application.ingestion import IngestCorpusUseCase
from easyoptics.application.publication import (
    PublishCorpusUseCase,
    ReviewCorpusUseCase,
)
from easyoptics.application.retirement import (
    NonCommercialReportUseCase,
    RetireSourceUseCase,
)
from easyoptics.application.validation import ValidateStagingUseCase
from easyoptics.domain.embeddings import EmbeddingModel
from easyoptics.domain.evaluation import ChunkRetriever
from easyoptics.domain.golden_dataset import GoldenDataset
from easyoptics.infrastructure.admission import check_directory_admission
from easyoptics.infrastructure.chunker import SectionChunker
from easyoptics.infrastructure.corpus_publication_repository import (
    PostgresCorpusPublicationRepository,
)
from easyoptics.infrastructure.corpus_repository import PostgresCorpusRepository
from easyoptics.infrastructure.corpus_retirement_repository import (
    PostgresCorpusRetirementRepository,
)
from easyoptics.infrastructure.corpus_validation_repository import (
    PostgresCorpusValidationRepository,
)
from easyoptics.infrastructure.embedding_repository import PostgresEmbeddingRepository
from easyoptics.infrastructure.golden_dataset import load_golden_dataset
from easyoptics.infrastructure.manifest import load_source_manifest
from easyoptics.infrastructure.pdf_loader import PdfMinerLoader
from easyoptics.presentation.api import create_app
from easyoptics.presentation.cli import execute_cli
from easyoptics.presentation.eval_cli import execute_eval_cli

# SEC-001 and T-01: the API listens only on the local machine. This is not
# configurable on purpose; the deployment ADR of F9 decides if that changes.
API_HOST = "127.0.0.1"
API_PORT_VAR = "EASYOPTICS_API_PORT"
DEFAULT_API_PORT = 8000

DATABASE_URL_VAR = "DATABASE_URL"
INGEST_DB_ENV_VAR = "EASYOPTICS_INGEST_DB_PASSWORD"
INGEST_ROLE = "easyoptics_ingest"


@dataclass(frozen=True)
class ApiSettings:
    """Where the API listens."""

    host: str
    port: int


def load_api_settings(environ: Mapping[str, str] = os.environ) -> ApiSettings:
    """Read the API settings from the environment."""
    raw_port = environ.get(API_PORT_VAR, "").strip()
    if not raw_port:
        return ApiSettings(host=API_HOST, port=DEFAULT_API_PORT)
    try:
        port = int(raw_port)
    except ValueError:
        port = 0
    if not 1 <= port <= 65535:
        raise SystemExit(
            f"{API_PORT_VAR} must be a port number between 1 and 65535, "
            f"not {raw_port!r}."
        )
    return ApiSettings(host=API_HOST, port=port)


def api_server_config(settings: ApiSettings) -> uvicorn.Config:
    """Build the server configuration for the API."""
    return uvicorn.Config(create_app(), host=settings.host, port=settings.port)


def serve_api() -> None:
    """Run the API: the `easyoptics-api` command."""
    uvicorn.Server(api_server_config(load_api_settings())).run()


def load_ingest_database_url(environ: Mapping[str, str] = os.environ) -> URL:
    """Build the `easyoptics_ingest` database URL from environment variables."""
    raw_url = environ.get(DATABASE_URL_VAR, "").strip()
    if not raw_url:
        raise SystemExit(
            f"{DATABASE_URL_VAR} is not set. Copy .env.example to .env and fill it in."
        )
    password = environ.get(INGEST_DB_ENV_VAR, "")
    if not password:
        raise SystemExit(
            f"{INGEST_DB_ENV_VAR} is not set. Copy .env.example to .env and fill it in."
        )
    return make_url(raw_url).set(username=INGEST_ROLE, password=password)


def build_ingest_use_case(
    engine: Engine,
    *,
    embedding_model: EmbeddingModel | None = None,
) -> IngestCorpusUseCase:
    """Wire all ingestion adapters to `IngestCorpusUseCase`."""
    embedding_step = (
        EmbedDocumentVersionUseCase(
            model=embedding_model,
            repository=PostgresEmbeddingRepository(engine),
        )
        if embedding_model is not None
        else None
    )
    return IngestCorpusUseCase(
        manifest_loader=load_source_manifest,
        admission_checker=check_directory_admission,
        pdf_loader=PdfMinerLoader(),
        chunker=SectionChunker(),
        repository=PostgresCorpusRepository(engine),
        embedding_step=embedding_step,
    )


def build_validate_use_case(engine: Engine) -> ValidateStagingUseCase:
    """Wire validation adapters to `ValidateStagingUseCase`."""
    return ValidateStagingUseCase(
        manifest_loader=load_source_manifest,
        repository=PostgresCorpusValidationRepository(engine),
    )


def build_review_use_case(engine: Engine) -> ReviewCorpusUseCase:
    """Wire publication repository to `ReviewCorpusUseCase`."""
    return ReviewCorpusUseCase(
        repository=PostgresCorpusPublicationRepository(engine),
    )


def build_publish_use_case(engine: Engine) -> PublishCorpusUseCase:
    """Wire publication repository to `PublishCorpusUseCase`."""
    return PublishCorpusUseCase(
        repository=PostgresCorpusPublicationRepository(engine),
    )


def build_retire_use_case(engine: Engine) -> RetireSourceUseCase:
    """Wire retirement repository to `RetireSourceUseCase`."""
    return RetireSourceUseCase(
        repository=PostgresCorpusRetirementRepository(engine),
    )


def build_non_commercial_report_use_case(
    engine: Engine,
) -> NonCommercialReportUseCase:
    """Wire retirement repository to `NonCommercialReportUseCase`."""
    return NonCommercialReportUseCase(
        repository=PostgresCorpusRetirementRepository(engine),
    )


def run_cli(argv: Sequence[str] | None = None) -> None:
    """Run the ingestion CLI: the `easyoptics-ingest` command."""
    engine: Engine | None = None

    def get_engine() -> Engine:
        nonlocal engine
        if engine is None:
            engine = create_engine(load_ingest_database_url(), pool_pre_ping=True)
        return engine

    def make_ingest_use_case() -> IngestCorpusUseCase:
        return build_ingest_use_case(get_engine())

    def make_validate_use_case() -> ValidateStagingUseCase:
        return build_validate_use_case(get_engine())

    def make_review_use_case() -> ReviewCorpusUseCase:
        return build_review_use_case(get_engine())

    def make_publish_use_case() -> PublishCorpusUseCase:
        return build_publish_use_case(get_engine())

    def make_retire_use_case() -> RetireSourceUseCase:
        return build_retire_use_case(get_engine())

    def make_non_commercial_use_case() -> NonCommercialReportUseCase:
        return build_non_commercial_report_use_case(get_engine())

    try:
        code = execute_cli(
            argv,
            ingest_use_case=make_ingest_use_case,
            validate_use_case=make_validate_use_case,
            review_use_case=make_review_use_case,
            publish_use_case=make_publish_use_case,
            retire_use_case=make_retire_use_case,
            non_commercial_use_case=make_non_commercial_use_case,
        )
    finally:
        if engine is not None:
            engine.dispose()
    if code != 0:
        raise SystemExit(code)


def _make_golden_dataset_loader(
    manifest_path: Path,
) -> Callable[[Path], GoldenDataset]:
    """Build a dataset loader validating `guides` sources against `manifest_path`."""

    def load(golden_dir: Path) -> GoldenDataset:
        manifest = load_source_manifest(manifest_path)
        known_ids = tuple(source.id for source in manifest.sources)
        return load_golden_dataset(golden_dir, known_source_ids=known_ids)

    return load


def build_validate_dataset_use_case(
    manifest_path: Path,
) -> ValidateGoldenDatasetUseCase:
    """Wire golden dataset validation against `manifest_path`."""
    return ValidateGoldenDatasetUseCase(_make_golden_dataset_loader(manifest_path))


def build_run_evaluation_cli_use_case(
    manifest_path: Path,
    *,
    retriever: ChunkRetriever | None = None,
) -> RunEvaluationCliUseCase:
    """Wire `RunEvaluationUseCase` and its CLI facade."""
    runner = RunEvaluationUseCase(
        _make_golden_dataset_loader(manifest_path),
        retriever=retriever,
    )
    return RunEvaluationCliUseCase(runner)


def run_eval_cli(argv: Sequence[str] | None = None) -> None:
    """Run the evaluation CLI: the `easyoptics-eval` command."""
    code = execute_eval_cli(
        argv,
        validate_use_case=build_validate_dataset_use_case,
        run_use_case=build_run_evaluation_cli_use_case,
    )
    if code != 0:
        raise SystemExit(code)
