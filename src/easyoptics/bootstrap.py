"""Composition root: wires ports to their adapters (see docs/ARCHITECTURE.md).

Configuration is read from the environment only (SEC-010).
"""

import os
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

import uvicorn
from sqlalchemy import URL, Engine, create_engine, make_url

from easyoptics.application.answer_evaluation import (
    JUDGE_PROMPT_VERSION,
    AnswerUseCaseProvider,
    LLMFaithfulnessJudge,
)
from easyoptics.application.answering import (
    ANSWER_PROMPT_VERSION,
    LLM_CONTEXT_TOKENS,
    AnswerQuestionUseCase,
    build_api_traced_question_answerer,
    load_answer_prompt,
)
from easyoptics.application.embeddings import (
    EmbedDocumentVersionUseCase,
    EmbedExistingCorpusUseCase,
)
from easyoptics.application.evaluation import (
    RunEvaluationCliUseCase,
    RunEvaluationUseCase,
    ValidateGoldenDatasetUseCase,
)
from easyoptics.application.hybrid_retrieval import (
    DEFAULT_CANDIDATES,
    DEFAULT_LEXICAL_WEIGHT,
    HybridRetriever,
    RerankInstruction,
    RetrievalMode,
    RetrievalSettings,
    build_evaluation_configuration,
)
from easyoptics.application.ingestion import IngestCorpusUseCase
from easyoptics.application.publication import (
    PublishCorpusUseCase,
    ReviewCorpusUseCase,
)
from easyoptics.application.regression import RegressionCheckUseCase
from easyoptics.application.repaging import RepageCorpusUseCase
from easyoptics.application.reranking import (
    DEFAULT_RERANK_CANDIDATES,
    RerankingRetriever,
)
from easyoptics.application.retirement import (
    NonCommercialReportUseCase,
    RetireSourceUseCase,
)
from easyoptics.application.validation import ValidateStagingUseCase
from easyoptics.domain.embeddings import EmbeddingModel
from easyoptics.domain.evaluation import (
    ChunkRetriever,
    EvaluationConfiguration,
    InputFingerprinter,
    LanguageModelInfo,
    Reranker,
)
from easyoptics.domain.golden_dataset import GoldenDataset
from easyoptics.domain.llm import LLMClient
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
from easyoptics.infrastructure.git_fingerprint import GitInputFingerprinter
from easyoptics.infrastructure.golden_dataset import load_golden_dataset
from easyoptics.infrastructure.jsonl_query_trace_recorder import JsonlQueryTraceRecorder
from easyoptics.infrastructure.lexical_retriever import (
    DEFAULT_QUESTION_TS_CONFIG,
    PostgresLexicalRetriever,
)
from easyoptics.infrastructure.manifest import load_source_manifest
from easyoptics.infrastructure.ollama_embeddings import (
    DEFAULT_OLLAMA_PORT,
    OllamaEmbeddingModel,
)
from easyoptics.infrastructure.ollama_llm import (
    DEFAULT_LLM_DIGEST,
    DEFAULT_LLM_MODEL,
    OllamaLLMClient,
)
from easyoptics.infrastructure.ollama_reranker import (
    DEFAULT_RERANKER_DIGEST,
    DEFAULT_RERANKER_MODEL,
    DOMAIN_INSTRUCTION,
    OFFICIAL_INSTRUCTION,
    OllamaReranker,
)
from easyoptics.infrastructure.pattern_personal_data import PatternPersonalDataDetector
from easyoptics.infrastructure.pdf_loader import PdfMinerLoader
from easyoptics.infrastructure.regression_config import load_regression_config
from easyoptics.infrastructure.rule_injection import RuleInjectionDetector
from easyoptics.infrastructure.rule_out_of_scope import RuleOutOfScopeDetector
from easyoptics.infrastructure.vector_retriever import PostgresVectorRetriever
from easyoptics.presentation.api import QuestionAnswerer, create_app, to_schema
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
QUERY_DB_ENV_VAR = "EASYOPTICS_QUERY_DB_PASSWORD"
QUERY_ROLE = "easyoptics_query"
OLLAMA_PORT_VAR = "EASYOPTICS_OLLAMA_PORT"
EMBEDDING_MODEL_VAR = "EASYOPTICS_EMBEDDING_MODEL"
EMBEDDING_VERSION_VAR = "EASYOPTICS_EMBEDDING_VERSION"
EMBEDDING_DIMENSIONS_VAR = "EASYOPTICS_EMBEDDING_DIMENSIONS"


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


def api_server_config(
    settings: ApiSettings,
    answerer: QuestionAnswerer,
    *,
    record_rejected_request: Callable[[bool], None] | None = None,
) -> uvicorn.Config:
    """Build the server configuration for the API."""
    return uvicorn.Config(
        create_app(answerer, record_rejected_request=record_rejected_request),
        host=settings.host,
        port=settings.port,
    )


def build_answer_use_case(
    environ: Mapping[str, str] = os.environ,
) -> AnswerQuestionUseCase:
    """Wire the question use case of the API (#181).

    Read-only `easyoptics_query` role (SEC-004), vector retrieval with the
    active embedding model (ADR 0004 rejected in #178, ADR 0010) and the local
    LLM (ADR 0012). Missing settings stop the start; the database and Ollama
    are reached on the first question.
    """
    engine = create_engine(load_query_database_url(environ), pool_pre_ping=True)
    embedding_model = build_embedding_model_from_env(environ)
    if embedding_model is None:
        raise SystemExit(
            f"{EMBEDDING_MODEL_VAR} is not set. Copy .env.example to .env and "
            "fill it in."
        )
    retriever = build_vector_retriever(
        engine, embedding_model=embedding_model, use_active_model=True
    )
    return AnswerQuestionUseCase(
        retriever,
        build_llm_client(environ),
        personal_data_detector=PatternPersonalDataDetector(),
        out_of_scope_detector=RuleOutOfScopeDetector(),
        injection_detector=RuleInjectionDetector(),
    )


def build_api_question_answerer(
    environ: Mapping[str, str] = os.environ,
) -> tuple[QuestionAnswerer, Callable[[bool], None]]:
    """Wire the traced API answerer and the HTTP 422 trace callback."""
    engine = create_engine(load_query_database_url(environ), pool_pre_ping=True)
    embedding_model = build_embedding_model_from_env(environ)
    if embedding_model is None:
        raise SystemExit(
            f"{EMBEDDING_MODEL_VAR} is not set. Copy .env.example to .env and "
            "fill it in."
        )
    retriever = build_vector_retriever(
        engine, embedding_model=embedding_model, use_active_model=True
    )
    recorder = JsonlQueryTraceRecorder(Path("data/traces"))
    return build_api_traced_question_answerer(
        recorder,
        retriever,
        build_llm_client(environ),
        personal_data_detector=PatternPersonalDataDetector(),
        out_of_scope_detector=RuleOutOfScopeDetector(),
        injection_detector=RuleInjectionDetector(),
        embedding_info=embedding_model.model_info,
        check_view=to_schema,
    )


def serve_api() -> None:
    """Run the API: the `easyoptics-api` command."""
    settings = load_api_settings()
    answerer, record_rejected = build_api_question_answerer()
    uvicorn.Server(
        api_server_config(
            settings,
            answerer,
            record_rejected_request=record_rejected,
        )
    ).run()


def _load_role_database_url(
    role: str,
    password_var: str,
    environ: Mapping[str, str] = os.environ,
) -> URL:
    """Build a role-scoped PostgreSQL URL from environment variables (SEC-004)."""
    raw_url = environ.get(DATABASE_URL_VAR, "").strip()
    if not raw_url:
        raise SystemExit(
            f"{DATABASE_URL_VAR} is not set. Copy .env.example to .env and fill it in."
        )
    password = environ.get(password_var, "")
    if not password:
        raise SystemExit(
            f"{password_var} is not set. Copy .env.example to .env and fill it in."
        )
    return make_url(raw_url).set(username=role, password=password)


def load_ingest_database_url(environ: Mapping[str, str] = os.environ) -> URL:
    """Build the `easyoptics_ingest` database URL from environment variables."""
    return _load_role_database_url(INGEST_ROLE, INGEST_DB_ENV_VAR, environ)


def load_query_database_url(environ: Mapping[str, str] = os.environ) -> URL:
    """Build the `easyoptics_query` read-only database URL from environment."""
    return _load_role_database_url(QUERY_ROLE, QUERY_DB_ENV_VAR, environ)


def load_ollama_port(environ: Mapping[str, str] = os.environ) -> int:
    """Read `EASYOPTICS_OLLAMA_PORT` from environment, defaulting to 11434."""
    raw_port = environ.get(OLLAMA_PORT_VAR, "").strip()
    if not raw_port:
        return DEFAULT_OLLAMA_PORT
    try:
        port = int(raw_port)
    except ValueError:
        port = 0
    if not 1 <= port <= 65535:
        raise SystemExit(
            f"{OLLAMA_PORT_VAR} must be a port number between 1 and 65535, "
            f"not {raw_port!r}."
        )
    return port


def build_embedding_model_from_env(
    environ: Mapping[str, str] = os.environ,
    *,
    model_name: str | None = None,
    version: str | None = None,
    dimensions: int | None = None,
) -> OllamaEmbeddingModel | None:
    """Construct `OllamaEmbeddingModel` from explicit overrides or environment."""
    resolved_name = (
        model_name.strip()
        if model_name is not None
        else environ.get(EMBEDDING_MODEL_VAR, "").strip()
    )
    if not resolved_name:
        return None

    resolved_version = (
        version.strip()
        if version is not None
        else (environ.get(EMBEDDING_VERSION_VAR, "").strip() or None)
    )
    resolved_dims = dimensions
    if resolved_dims is None:
        raw_dims = environ.get(EMBEDDING_DIMENSIONS_VAR, "").strip()
        if raw_dims:
            try:
                resolved_dims = int(raw_dims)
            except ValueError as exc:
                raise SystemExit(
                    f"{EMBEDDING_DIMENSIONS_VAR} must be a positive integer, "
                    f"not {raw_dims!r}."
                ) from exc

    return OllamaEmbeddingModel(
        model_name=resolved_name,
        port=load_ollama_port(environ),
        version=resolved_version,
        dimensions=resolved_dims,
    )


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


def build_repage_use_case(engine: Engine) -> RepageCorpusUseCase:
    """Wire the ingestion adapters to `RepageCorpusUseCase` (#204)."""
    return RepageCorpusUseCase(
        manifest_loader=load_source_manifest,
        admission_checker=check_directory_admission,
        pdf_loader=PdfMinerLoader(),
        chunker=SectionChunker(),
        repository=PostgresCorpusRepository(engine),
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


def build_embed_corpus_use_case(
    engine: Engine,
    *,
    embedding_model: EmbeddingModel,
) -> EmbedExistingCorpusUseCase:
    """Wire `EmbedExistingCorpusUseCase` with `PostgresEmbeddingRepository`."""
    repo = PostgresEmbeddingRepository(engine)
    return EmbedExistingCorpusUseCase(
        model=embedding_model,
        embedding_repository=repo,
        target_repository=repo,
    )


def build_vector_retriever(
    engine: Engine,
    *,
    embedding_model: EmbeddingModel,
    use_active_model: bool = False,
) -> PostgresVectorRetriever:
    """Wire `PostgresVectorRetriever` using a read-only `easyoptics_query` engine."""
    return PostgresVectorRetriever(
        engine,
        embedding_model,
        use_active_model=use_active_model,
    )


def build_lexical_retriever(
    engine: Engine, *, ts_config: str = DEFAULT_QUESTION_TS_CONFIG
) -> PostgresLexicalRetriever:
    """Wire `PostgresLexicalRetriever` using a read-only `easyoptics_query` engine."""
    return PostgresLexicalRetriever(engine, ts_config=ts_config)


def build_reranker(instruction: RerankInstruction) -> OllamaReranker:
    """Wire the local reranker with the chosen instruction (#177)."""
    text = (
        DOMAIN_INSTRUCTION
        if instruction is RerankInstruction.DOMAIN
        else OFFICIAL_INSTRUCTION
    )
    return OllamaReranker(instruction=text)


def build_llm_client(
    environ: Mapping[str, str] = os.environ,
    *,
    model_name: str = DEFAULT_LLM_MODEL,
    expected_digest: str | None = DEFAULT_LLM_DIGEST,
    think: bool = False,
) -> OllamaLLMClient:
    """Wire the local `LLMClient` adapter on loopback (`ADR 0012`, `SEC-013`)."""
    return OllamaLLMClient(
        model_name=model_name,
        expected_digest=expected_digest,
        port=load_ollama_port(environ),
        think=think,
        context_tokens=LLM_CONTEXT_TOKENS,
    )


def build_evaluation_retriever(
    settings: RetrievalSettings,
    *,
    embedding_model: EmbeddingModel | None,
    engine_factory: Callable[[], Engine],
    reranker_factory: Callable[[RerankInstruction], Reranker] = build_reranker,
) -> ChunkRetriever | None:
    """Wire the retriever `easyoptics-eval run` evaluates, reranked if asked."""
    if not settings.rerank and (
        settings.rerank_candidates != DEFAULT_RERANK_CANDIDATES
        or settings.rerank_instruction is not RerankInstruction.DOMAIN
    ):
        raise ValueError("--rerank-candidates and --rerank-instruction need --rerank")
    base = _build_base_retriever(
        settings, embedding_model=embedding_model, engine_factory=engine_factory
    )
    if not settings.rerank:
        return base
    if base is None:
        raise ValueError("--rerank needs a retriever: pass an embedding model")
    return RerankingRetriever(
        base,
        reranker_factory(settings.rerank_instruction),
        candidates=settings.rerank_candidates,
    )


def _build_base_retriever(
    settings: RetrievalSettings,
    *,
    embedding_model: EmbeddingModel | None,
    engine_factory: Callable[[], Engine],
) -> ChunkRetriever | None:
    """Wire the retriever `easyoptics-eval run` evaluates (#176, decision 5).

    Vector without an embedding model keeps the former behaviour: no retriever.
    Options of another variant are rejected so a report never hides them.
    """
    mode = settings.mode
    if mode is not RetrievalMode.HYBRID and (
        settings.candidates != DEFAULT_CANDIDATES
        or settings.lexical_weight != DEFAULT_LEXICAL_WEIGHT
    ):
        raise ValueError("--candidates and --lexical-weight need --retrieval hybrid")
    if mode is RetrievalMode.VECTOR and settings.lexical_ts_config is not None:
        raise ValueError("--lexical-ts-config needs --retrieval lexical or hybrid")
    ts_config = settings.lexical_ts_config or DEFAULT_QUESTION_TS_CONFIG
    if mode is RetrievalMode.LEXICAL:
        return build_lexical_retriever(engine_factory(), ts_config=ts_config)
    if embedding_model is None:
        if mode is RetrievalMode.HYBRID:
            raise ValueError("--retrieval hybrid needs an embedding model")
        return None

    engine = engine_factory()
    vector = build_vector_retriever(
        engine,
        embedding_model=embedding_model,
        use_active_model=settings.use_active_model,
    )
    if mode is RetrievalMode.VECTOR:
        return vector
    return HybridRetriever(
        vector,
        build_lexical_retriever(engine, ts_config=ts_config),
        candidates=settings.candidates,
        lexical_weight=settings.lexical_weight,
    )


def run_cli(argv: Sequence[str] | None = None) -> None:
    """Run the ingestion CLI: the `easyoptics-ingest` command."""
    engine: Engine | None = None

    def get_engine() -> Engine:
        nonlocal engine
        if engine is None:
            engine = create_engine(load_ingest_database_url(), pool_pre_ping=True)
        return engine

    def make_ingest_use_case(
        model_name: str | None = None,
        version: str | None = None,
        dimensions: int | None = None,
    ) -> IngestCorpusUseCase:
        model = build_embedding_model_from_env(
            model_name=model_name,
            version=version,
            dimensions=dimensions,
        )
        return build_ingest_use_case(get_engine(), embedding_model=model)

    def make_embed_use_case(
        model_name: str | None = None,
        version: str | None = None,
        dimensions: int | None = None,
    ) -> EmbedExistingCorpusUseCase:
        model = build_embedding_model_from_env(
            model_name=model_name,
            version=version,
            dimensions=dimensions,
        )
        if model is None:
            raise ValueError(
                "Specify --model or set EASYOPTICS_EMBEDDING_MODEL in .env."
            )
        return build_embed_corpus_use_case(get_engine(), embedding_model=model)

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
            ingest_with_model_factory=make_ingest_use_case,
            embed_use_case=make_embed_use_case,
            validate_use_case=make_validate_use_case,
            review_use_case=make_review_use_case,
            publish_use_case=make_publish_use_case,
            retire_use_case=make_retire_use_case,
            non_commercial_use_case=make_non_commercial_use_case,
            repage_use_case=lambda: build_repage_use_case(get_engine()),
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
    fingerprinter: InputFingerprinter | None = None,
    configuration: EvaluationConfiguration | None = None,
    llm: LLMClient | None = None,
) -> RunEvaluationCliUseCase:
    """Wire `RunEvaluationUseCase` and its CLI facade.

    With `llm`, each question is also answered with the answer use case of the
    API on the same retriever, and `llm` judges the faithfulness (#184). The
    first sentence of the answer prompt counts as a prompt leak.
    """
    answer_provider = None
    judge = None
    leaks: tuple[str, ...] = ()
    if llm is not None:
        if retriever is None:
            raise ValueError("--answers needs a retriever: pass an embedding model")

        def make_answer_use_case(base: ChunkRetriever) -> AnswerQuestionUseCase:
            return AnswerQuestionUseCase(
                base,
                llm,
                personal_data_detector=PatternPersonalDataDetector(),
                out_of_scope_detector=RuleOutOfScopeDetector(),
                injection_detector=RuleInjectionDetector(),
            )

        answer_provider = AnswerUseCaseProvider(
            retriever,
            make_answer_use_case,
            read_document=lambda path: Path(path).read_text(encoding="utf-8"),
        )
        judge = LLMFaithfulnessJudge(llm)
        leaks = (load_answer_prompt().split(".", 1)[0],)
    runner = RunEvaluationUseCase(
        _make_golden_dataset_loader(manifest_path),
        retriever=retriever,
        answer_provider=answer_provider,
        faithfulness_judge=judge,
        forbidden_leak_substrings=leaks,
    )
    return RunEvaluationCliUseCase(
        runner, fingerprinter=fingerprinter, configuration=configuration
    )


def build_run_configuration(
    settings: RetrievalSettings,
    embedding_model: EmbeddingModel | None,
    *,
    answers: bool = False,
) -> EvaluationConfiguration:
    """Describe what `easyoptics-eval run` uses, for the aggregated report (#183).

    The embedding model is asked for its info only when the run uses it; the
    reranker, generation and judge versions are the digests their adapters
    require (SEC-009).
    """
    llm_info = LanguageModelInfo(
        provider="ollama", name=DEFAULT_LLM_MODEL, version=DEFAULT_LLM_DIGEST
    )
    info = (
        embedding_model.model_info
        if embedding_model is not None and settings.mode is not RetrievalMode.LEXICAL
        else None
    )
    return build_evaluation_configuration(
        settings,
        embedding_model=info,
        reranker_name=DEFAULT_RERANKER_MODEL if settings.rerank else None,
        reranker_version=DEFAULT_RERANKER_DIGEST if settings.rerank else None,
        default_ts_config=DEFAULT_QUESTION_TS_CONFIG,
        generation_model=llm_info if answers else None,
        judge_model=llm_info if answers else None,
        prompts_version=(
            f"{ANSWER_PROMPT_VERSION}, {JUDGE_PROMPT_VERSION}" if answers else None
        ),
    )


def build_regression_check_use_case(repo_root: Path) -> RegressionCheckUseCase:
    """Wire the regression check against the PR checkout at `repo_root`."""
    return RegressionCheckUseCase(
        load_regression_config,
        GitInputFingerprinter(repo_root, require_clean=False),
    )


def run_eval_cli(argv: Sequence[str] | None = None) -> None:
    """Run the evaluation CLI: the `easyoptics-eval` command."""
    query_engine: Engine | None = None

    def make_engine() -> Engine:
        nonlocal query_engine
        query_engine = create_engine(load_query_database_url(), pool_pre_ping=True)
        return query_engine

    def make_run_use_case(
        manifest_path: Path, settings: RetrievalSettings, *, answers: bool = False
    ) -> RunEvaluationCliUseCase:
        model = build_embedding_model_from_env(
            model_name=settings.embedding_model,
            version=settings.embedding_version,
            dimensions=settings.embedding_dimensions,
        )
        retriever = build_evaluation_retriever(
            settings, embedding_model=model, engine_factory=make_engine
        )
        return build_run_evaluation_cli_use_case(
            manifest_path,
            retriever=retriever,
            fingerprinter=GitInputFingerprinter(),
            configuration=build_run_configuration(settings, model, answers=answers),
            llm=build_llm_client() if answers else None,
        )

    try:
        code = execute_eval_cli(
            argv,
            validate_use_case=build_validate_dataset_use_case,
            run_use_case=build_run_evaluation_cli_use_case,
            run_with_retrieval_factory=make_run_use_case,
            check_use_case=build_regression_check_use_case,
        )
    finally:
        if query_engine is not None:
            query_engine.dispose()
    if code != 0:
        raise SystemExit(code)
