"""Integration tests for the synthetic volume data generator (#257).

Each test loads a small volume into a throwaway database whose name ends in
`_volume`, created in the test server and dropped at the end.
"""

import logging
import uuid
from collections.abc import Iterator, Sequence

import generate_volume_data as gvd
import psycopg
import pytest
from conftest import QUERY_PASSWORD_VAR, required_env
from psycopg import sql
from sqlalchemy import Engine, create_engine, make_url, text
from sqlalchemy.pool import NullPool

from easyoptics.bootstrap import build_vector_retriever
from easyoptics.domain.embeddings import EmbeddingModelInfo

pytestmark = pytest.mark.integration

QUERY_ROLE = "easyoptics_query"
DOCUMENTS = 6
CHUNKS = 120
SEED = 3


@pytest.fixture(autouse=True)
def restore_logging() -> Iterator[None]:
    """Undo the logging setup of Alembic, which binds a handler to `sys.stderr`."""
    root = logging.getLogger()
    handlers, level = list(root.handlers), root.level
    loggers = [
        (logger, logger.disabled, logger.level, list(logger.handlers))
        for logger in logging.Logger.manager.loggerDict.values()
        if isinstance(logger, logging.Logger)
    ]
    yield
    root.handlers[:], root.level = handlers, level
    for logger, disabled, logger_level, logger_handlers in loggers:
        logger.disabled, logger.level = disabled, logger_level
        logger.handlers[:] = logger_handlers


def _conninfo(url_text: str) -> str:
    url = make_url(url_text).set(drivername="postgresql")
    return url.render_as_string(hide_password=False)


@pytest.fixture
def volume_url(test_database_url: str) -> Iterator[str]:
    """URL of an empty database named `<unique>_volume`; dropped afterwards."""
    name = f"it_{uuid.uuid4().hex[:12]}_volume"
    admin = _conninfo(test_database_url)
    with psycopg.connect(admin, autocommit=True) as conn:
        conn.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
    url = make_url(test_database_url).set(database=name)
    try:
        yield url.render_as_string(hide_password=False)
    finally:
        with psycopg.connect(admin, autocommit=True) as conn:
            conn.execute(
                sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(
                    sql.Identifier(name)
                )
            )


@pytest.fixture
def env(volume_url: str, test_database_url: str) -> dict[str, str]:
    """Environment of the script: the real database has a stand-in name."""
    stand_in = make_url(test_database_url).set(database="easyoptics_stand_in")
    return {
        gvd.VOLUME_URL_VAR: volume_url,
        gvd.DATABASE_URL_VAR: stand_in.render_as_string(hide_password=False),
        gvd.TEST_DATABASE_URL_VAR: test_database_url,
    }


def _password(url_text: str) -> str:
    password = make_url(url_text).password
    assert password
    return password


def _scalar(url_text: str, query: str) -> object:
    with psycopg.connect(_conninfo(url_text)) as conn:
        row = conn.execute(query).fetchone()
    assert row is not None
    return row[0]


def _counts(url_text: str) -> tuple[object, ...]:
    with psycopg.connect(_conninfo(url_text)) as conn:
        row = conn.execute(
            "SELECT (SELECT count(*) FROM source), "
            "(SELECT count(*) FROM document_version), "
            "(SELECT count(*) FROM chunk), "
            "(SELECT count(*) FROM chunk_embedding), "
            "(SELECT count(*) FROM embedding_model)"
        ).fetchone()
    assert row is not None
    return tuple(row)


def _generate(env: dict[str, str]) -> int:
    return gvd.main(
        [
            "--documents",
            str(DOCUMENTS),
            "--chunks",
            str(CHUNKS),
            "--seed",
            str(SEED),
        ],
        env,
    )


def test_small_volume_has_the_requested_counts_and_index(
    env: dict[str, str], capfd: pytest.CaptureFixture[str]
) -> None:
    url = env[gvd.VOLUME_URL_VAR]

    assert _generate(env) == 0

    output = capfd.readouterr().out
    assert f"Documents: {DOCUMENTS}. Chunks: {CHUNKS}. Embeddings: {CHUNKS}." in output
    assert _password(url) not in output
    assert _counts(url) == (DOCUMENTS, DOCUMENTS, CHUNKS, CHUNKS, 1)
    # RF-09: the index of the active model exists, built by the migration.
    assert (
        _scalar(
            url,
            "SELECT count(*) FROM pg_indexes WHERE tablename = 'chunk_embedding' "
            "AND indexname LIKE 'ix_chunk_embedding_hnsw_model_%'",
        )
        == 1
    )
    # RF-05: one active model of 1024 dimensions, everything published and live.
    assert (
        _scalar(
            url,
            "SELECT count(*) FROM embedding_model "
            "WHERE status = 'active' AND dimensions = 1024",
        )
        == 1
    )
    assert (
        _scalar(
            url,
            "SELECT (SELECT count(*) FROM chunk WHERE status <> 'published' "
            "OR retired_at IS NOT NULL) + (SELECT count(*) FROM document_version "
            "WHERE status <> 'published' OR retired_at IS NOT NULL)",
        )
        == 0
    )
    # RF-09: statistics are up to date after VACUUM (ANALYZE).
    assert (
        _scalar(
            url,
            "SELECT count(*) FROM pg_stat_user_tables "
            "WHERE relname = 'chunk' AND last_analyze IS NOT NULL",
        )
        == 1
    )


class _SyntheticQueryEmbedder:
    """Query embedder with the model info of the synthetic data."""

    def __init__(self, vector: Sequence[float]) -> None:
        self._vector = tuple(vector)

    @property
    def model_info(self) -> EmbeddingModelInfo:
        return EmbeddingModelInfo(
            provider=gvd.MODEL_PROVIDER,
            name=gvd.MODEL_NAME,
            version=gvd.MODEL_VERSION,
            dimensions=gvd.EMBEDDING_DIMENSIONS,
        )

    def embed(self, texts: Sequence[str]) -> list[tuple[float, ...]]:
        return [self._vector for _ in texts]


@pytest.fixture
def query_engine(env: dict[str, str]) -> Iterator[Engine]:
    url = make_url(env[gvd.VOLUME_URL_VAR]).set(
        username=QUERY_ROLE, password=required_env(QUERY_PASSWORD_VAR)
    )
    engine = create_engine(url, poolclass=NullPool)
    yield engine
    engine.dispose()


def test_vector_retriever_works_on_generated_data(
    env: dict[str, str], query_engine: Engine
) -> None:
    assert _generate(env) == 0
    plans = gvd.plan_documents(SEED, DOCUMENTS, CHUNKS)
    # A document index past the loaded ones gives a vector of the same distribution
    # that is not stored (docs/COMMANDS.md, "Datos de volumen").
    query = next(gvd.document_vectors(SEED, DOCUMENTS, [0], gvd.corpus_direction(SEED)))
    retriever = build_vector_retriever(
        query_engine,
        embedding_model=_SyntheticQueryEmbedder(query),
        use_active_model=True,
    )

    results = retriever.retrieve("synthetic query", top_k=10)

    assert len(results) == 10
    assert all(chunk.content for chunk in results)
    with query_engine.connect() as conn:
        under_references = set(
            conn.execute(
                text(
                    "SELECT c.id FROM chunk c WHERE EXISTS (SELECT 1 FROM "
                    "unnest(c.section_path) AS heading "
                    "WHERE heading ~* '^(\\d+\\.?\\s+)?(references|bibliography)$')"
                )
            ).scalars()
        )
    # The data does have chunks under references; none of them is returned.
    assert under_references
    assert sum(plan.reference_chunks for plan in plans) == len(under_references)
    assert {chunk.chunk_id for chunk in results}.isdisjoint(under_references)
    scores = [chunk.score or 0.0 for chunk in results]
    assert scores == sorted(scores, reverse=True)


def test_second_run_is_rejected_and_changes_nothing(
    env: dict[str, str], capfd: pytest.CaptureFixture[str]
) -> None:
    url = env[gvd.VOLUME_URL_VAR]
    assert _generate(env) == 0
    before = _counts(url)
    capfd.readouterr()

    assert _generate(env) == 1

    captured = capfd.readouterr()
    assert "already has tables" in captured.err
    assert _password(url) not in captured.out + captured.err
    assert _counts(url) == before
