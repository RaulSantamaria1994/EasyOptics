"""Integration checks for corpus tables, indexes, constraints, and roles."""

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
def corpus_database(alembic_config: Config, test_database_url: str) -> Iterator[str]:
    command.upgrade(alembic_config, "head")
    try:
        yield test_database_url
    finally:
        command.downgrade(alembic_config, "base")


def engine_as(database_url: str, role: str, password_var: str) -> Engine:
    url = make_url(database_url).set(username=role, password=required_env(password_var))
    return create_engine(url, poolclass=NullPool)


@pytest.fixture
def ingest_engine(corpus_database: str) -> Iterator[Engine]:
    engine = engine_as(corpus_database, INGEST_ROLE, INGEST_PASSWORD_VAR)
    yield engine
    engine.dispose()


@pytest.fixture
def query_engine(corpus_database: str) -> Iterator[Engine]:
    engine = engine_as(corpus_database, QUERY_ROLE, QUERY_PASSWORD_VAR)
    yield engine
    engine.dispose()


def insert_sample_source(
    engine: Engine,
    source_id: str = "tfos-dews-iii-editorial",
    kind: str = "guideline",
    market: str | None = None,
    valid_from: date | None = None,
) -> None:
    with engine.begin() as conn:
        conn.execute(
            text(
                """
                INSERT INTO source (
                    id, kind, title, holder, url, doi, license, license_url,
                    license_checked_at, tdm_reservation, tdm_checked_at,
                    permission_ref, non_commercial, language, market, valid_from,
                    sha256, downloaded_at
                ) VALUES (
                    :id, :kind, :title, :holder, :url, :doi, :license, :license_url,
                    :license_checked_at, :tdm_reservation, :tdm_checked_at,
                    :permission_ref, :non_commercial, :language, :market, :valid_from,
                    :sha256, :downloaded_at
                )
                """
            ),
            {
                "id": source_id,
                "kind": kind,
                "title": "Sample Guideline",
                "holder": "TFOS",
                "url": "https://example.org/doc.pdf",
                "doi": "10.1000/sample",
                "license": "CC-BY-4.0",
                "license_url": "https://creativecommons.org/licenses/by/4.0/",
                "license_checked_at": date(2026, 12, 3),
                "tdm_reservation": "none",
                "tdm_checked_at": date(2026, 12, 3),
                "permission_ref": None,
                "non_commercial": False,
                "language": "en",
                "market": market,
                "valid_from": valid_from,
                "sha256": "a" * 64,
                "downloaded_at": date(2026, 12, 7),
            },
        )


def test_expected_indexes_and_gin_method_exist(corpus_database: str) -> None:
    engine = create_engine(corpus_database, poolclass=NullPool)
    with engine.connect() as conn:
        rows = conn.execute(
            text(
                """
                SELECT i.relname AS index_name, am.amname AS access_method
                FROM pg_class i
                JOIN pg_index ix ON ix.indexrelid = i.oid
                JOIN pg_class t ON t.oid = ix.indrelid
                JOIN pg_namespace n ON n.oid = t.relnamespace
                JOIN pg_am am ON am.oid = i.relam
                WHERE n.nspname = 'public'
                  AND t.relname IN ('document_version', 'chunk')
                """
            )
        ).all()
    engine.dispose()

    index_methods = {name: method for name, method in rows}
    expected_btree = {
        "ix_document_version_source_id",
        "ix_document_version_market",
        "ix_document_version_status",
        "ix_chunk_source_id",
        "ix_chunk_market",
        "ix_chunk_status",
        "ix_chunk_document_version_id",
    }
    for name in expected_btree:
        assert index_methods.get(name) == "btree"
    assert index_methods.get("ix_chunk_search_vector") == "gin"


def test_ingest_writes_and_query_reads_corpus_rows(
    ingest_engine: Engine, query_engine: Engine
) -> None:
    insert_sample_source(ingest_engine)
    with ingest_engine.begin() as conn:
        version_id = conn.execute(
            text(
                """
                INSERT INTO document_version (
                    source_id, sha256, content_sha256, language, market
                )
                VALUES (:source_id, :sha256, :content_sha256, :language, :market)
                RETURNING id
                """
            ),
            {
                "source_id": "tfos-dews-iii-editorial",
                "sha256": "a" * 64,
                "content_sha256": "b" * 64,
                "language": "en",
                "market": None,
            },
        ).scalar_one()
        conn.execute(
            text(
                """
                INSERT INTO chunk (
                    document_version_id, source_id, market, stable_id, chunk_index,
                    section_path, page_start, page_end, content, content_hash,
                    search_vector
                ) VALUES (
                    :version_id, :source_id, :market, :stable_id, :chunk_index,
                    :section_path, :page_start, :page_end, :content, :content_hash,
                    to_tsvector('english', :content)
                )
                """
            ),
            {
                "version_id": version_id,
                "source_id": "tfos-dews-iii-editorial",
                "market": None,
                "stable_id": "tfos-dews-iii-editorial:0",
                "chunk_index": 0,
                "section_path": ["1. Introduction", "1.1 Scope"],
                "page_start": 1,
                "page_end": 2,
                "content": "Tear film osmolarity diagnostic guidance.",
                "content_hash": "b" * 64,
            },
        )

    with query_engine.connect() as conn:
        matched = conn.execute(
            text(
                """
                SELECT c.stable_id, c.section_path, c.status
                FROM chunk c
                WHERE c.search_vector @@ plainto_tsquery('english', :query)
                """
            ),
            {"query": "osmolarity guidance"},
        ).one()
    assert matched == (
        "tfos-dews-iii-editorial:0",
        ["1. Introduction", "1.1 Scope"],
        "staging",
    )

    with pytest.raises(ProgrammingError) as exc_info, query_engine.begin() as conn:
        conn.execute(text("DELETE FROM chunk"))
    assert isinstance(exc_info.value.orig, InsufficientPrivilege)


def test_corpus_constraints_reject_invalid_rows(ingest_engine: Engine) -> None:
    with pytest.raises(IntegrityError):
        insert_sample_source(
            ingest_engine, source_id="ds-missing-market", kind="datasheet"
        )

    with pytest.raises(IntegrityError):
        insert_sample_source(
            ingest_engine,
            source_id="cat-missing-valid-from",
            kind="catalog",
            market="ES",
        )

    insert_sample_source(ingest_engine, source_id="valid-src")
    with ingest_engine.begin() as conn:
        version_id = conn.execute(
            text(
                """
                INSERT INTO document_version (
                    source_id, sha256, content_sha256, language, status
                )
                VALUES (:source_id, :sha256, :content_sha256, 'en', 'staging')
                RETURNING id
                """
            ),
            {"source_id": "valid-src", "sha256": "c" * 64, "content_sha256": "e" * 64},
        ).scalar_one()

    with pytest.raises(IntegrityError), ingest_engine.begin() as conn:
        conn.execute(
            text(
                """
                INSERT INTO document_version (
                    source_id, sha256, content_sha256, language, status
                )
                VALUES (:source_id, :sha256, :content_sha256, 'en', 'invalid_status')
                """
            ),
            {"source_id": "valid-src", "sha256": "d" * 64, "content_sha256": "e" * 64},
        )

    with pytest.raises(IntegrityError), ingest_engine.begin() as conn:
        conn.execute(
            text(
                """
                INSERT INTO document_version (
                    source_id, sha256, content_sha256, language
                )
                VALUES (:source_id, :sha256, :content_sha256, 'en')
                """
            ),
            {"source_id": "valid-src", "sha256": "c" * 64, "content_sha256": "e" * 64},
        )

    with pytest.raises(IntegrityError), ingest_engine.begin() as conn:
        conn.execute(
            text(
                """
                INSERT INTO chunk (
                    document_version_id, source_id, stable_id, chunk_index,
                    section_path, page_start, page_end, content, content_hash,
                    search_vector
                ) VALUES (
                    :version_id, :source_id, 's0', 0, :section_path, 3, 2,
                    'bad pages', :content_hash, to_tsvector('english', 'bad pages')
                )
                """
            ),
            {
                "version_id": version_id,
                "source_id": "valid-src",
                "section_path": ["Sec"],
                "content_hash": "e" * 64,
            },
        )

    with pytest.raises(IntegrityError), ingest_engine.begin() as conn:
        conn.execute(text("DELETE FROM source WHERE id = 'valid-src'"))
