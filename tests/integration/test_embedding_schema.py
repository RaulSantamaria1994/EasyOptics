"""Integration tests for embedding_model and chunk_embedding (ADR 0010)."""

from collections.abc import Iterator
from datetime import date

import pytest
from alembic import command
from alembic.config import Config
from conftest import INGEST_PASSWORD_VAR, QUERY_PASSWORD_VAR, required_env
from psycopg.errors import InsufficientPrivilege
from sqlalchemy import Engine, create_engine, make_url, text
from sqlalchemy.exc import IntegrityError, ProgrammingError
from sqlalchemy.pool import NullPool

pytestmark = pytest.mark.integration

QUERY_ROLE = "easyoptics_query"
INGEST_ROLE = "easyoptics_ingest"


@pytest.fixture
def embedding_database(alembic_config: Config, test_database_url: str) -> Iterator[str]:
    command.upgrade(alembic_config, "head")
    try:
        yield test_database_url
    finally:
        command.downgrade(alembic_config, "base")


def engine_as(database_url: str, role: str, password_var: str) -> Engine:
    url = make_url(database_url).set(username=role, password=required_env(password_var))
    return create_engine(url, poolclass=NullPool)


@pytest.fixture
def ingest_engine(embedding_database: str) -> Iterator[Engine]:
    engine = engine_as(embedding_database, INGEST_ROLE, INGEST_PASSWORD_VAR)
    yield engine
    engine.dispose()


@pytest.fixture
def query_engine(embedding_database: str) -> Iterator[Engine]:
    engine = engine_as(embedding_database, QUERY_ROLE, QUERY_PASSWORD_VAR)
    yield engine
    engine.dispose()


def seed_chunk(ingest_engine: Engine) -> int:
    with ingest_engine.begin() as conn:
        conn.execute(
            text(
                """
                INSERT INTO source (
                    id, kind, title, holder, url, license, license_url,
                    license_checked_at, tdm_reservation, tdm_checked_at,
                    non_commercial, language, sha256, downloaded_at
                ) VALUES (
                    'seed-src', 'guideline', 'Seed', 'TFOS',
                    'https://example.org/seed.pdf', 'CC-BY-4.0',
                    'https://creativecommons.org/licenses/by/4.0/',
                    :checked, 'none', :checked, false, 'en', :sha, :checked
                )
                """
            ),
            {"checked": date(2026, 12, 7), "sha": "a" * 64},
        )
        version_id = conn.execute(
            text(
                """
                INSERT INTO document_version (
                    source_id, sha256, content_sha256, language
                )
                VALUES ('seed-src', :sha, :sha, 'en')
                RETURNING id
                """
            ),
            {"sha": "a" * 64},
        ).scalar_one()
        chunk_id = conn.execute(
            text(
                """
                INSERT INTO chunk (
                    document_version_id, source_id, stable_id, chunk_index,
                    section_path, page_start, page_end, content, content_hash,
                    search_vector
                ) VALUES (
                    :version_id, 'seed-src', 'seed-src:0', 0, :section_path,
                    1, 1, 'Dry eye diagnostics.', :content_hash,
                    to_tsvector('english', 'Dry eye diagnostics.')
                )
                RETURNING id
                """
            ),
            {
                "version_id": version_id,
                "section_path": ["1. Intro"],
                "content_hash": "b" * 64,
            },
        ).scalar_one()
    return int(chunk_id)


def test_models_with_different_dimensions_coexist_and_active_filters(
    ingest_engine: Engine, query_engine: Engine
) -> None:
    chunk_id = seed_chunk(ingest_engine)

    with ingest_engine.begin() as conn:
        model_a = conn.execute(
            text(
                """
                INSERT INTO embedding_model (
                    provider, name, version, dimensions, status, activated_at
                ) VALUES ('fake', 'model-a', '1', 3, 'active', now())
                RETURNING id
                """
            )
        ).scalar_one()
        model_b = conn.execute(
            text(
                """
                INSERT INTO embedding_model (
                    provider, name, version, dimensions, status
                ) VALUES ('fake', 'model-b', '2', 5, 'building')
                RETURNING id
                """
            )
        ).scalar_one()

        conn.execute(
            text(
                """
                INSERT INTO chunk_embedding (
                    chunk_id, embedding_model_id, embedding, content_hash
                ) VALUES
                    (:chunk_id, :model_a, CAST(:vec_a AS vector), :hash),
                    (:chunk_id, :model_b, CAST(:vec_b AS vector), :hash)
                """
            ),
            {
                "chunk_id": chunk_id,
                "model_a": model_a,
                "model_b": model_b,
                "vec_a": "[0.1,0.2,0.3]",
                "vec_b": "[0.1,0.2,0.3,0.4,0.5]",
                "hash": "b" * 64,
            },
        )

    with query_engine.connect() as conn:
        active_rows = conn.execute(
            text(
                """
                SELECT em.name, ce.content_hash
                FROM chunk_embedding ce
                JOIN embedding_model em ON em.id = ce.embedding_model_id
                WHERE em.status = 'active'
                """
            )
        ).all()
    assert active_rows == [("model-a", "b" * 64)]

    with pytest.raises(ProgrammingError) as exc_info, query_engine.begin() as conn:
        conn.execute(text("DELETE FROM chunk_embedding"))
    assert isinstance(exc_info.value.orig, InsufficientPrivilege)


def test_single_active_model_and_constraints_are_enforced(
    ingest_engine: Engine,
) -> None:
    chunk_id = seed_chunk(ingest_engine)

    with ingest_engine.begin() as conn:
        first_id = conn.execute(
            text(
                """
                INSERT INTO embedding_model (
                    provider, name, version, dimensions, status
                ) VALUES ('fake', 'm1', '1', 4, 'active')
                RETURNING id
                """
            )
        ).scalar_one()

    with pytest.raises(IntegrityError), ingest_engine.begin() as conn:
        conn.execute(
            text(
                """
                INSERT INTO embedding_model (
                    provider, name, version, dimensions, status
                ) VALUES ('fake', 'm2', '1', 4, 'active')
                """
            )
        )

    with ingest_engine.begin() as conn:
        conn.execute(
            text(
                "UPDATE embedding_model SET status = 'retired', retired_at = now()"
                " WHERE id = :id"
            ),
            {"id": first_id},
        )
        second_id = conn.execute(
            text(
                """
                INSERT INTO embedding_model (
                    provider, name, version, dimensions, status, activated_at
                ) VALUES ('fake', 'm2', '1', 4, 'active', now())
                RETURNING id
                """
            )
        ).scalar_one()
        conn.execute(
            text(
                """
                INSERT INTO chunk_embedding (
                    chunk_id, embedding_model_id, embedding, content_hash
                ) VALUES (:chunk_id, :model_id, CAST(:vec AS vector), :hash)
                """
            ),
            {
                "chunk_id": chunk_id,
                "model_id": second_id,
                "vec": "[0.5,0.5,0.5,0.5]",
                "hash": "b" * 64,
            },
        )

    with pytest.raises(IntegrityError), ingest_engine.begin() as conn:
        conn.execute(
            text(
                """
                INSERT INTO embedding_model (
                    provider, name, version, dimensions, status
                ) VALUES ('fake', 'bad', '1', 0, 'building')
                """
            )
        )

    with pytest.raises(IntegrityError), ingest_engine.begin() as conn:
        conn.execute(
            text("DELETE FROM embedding_model WHERE id = :id"),
            {"id": second_id},
        )
