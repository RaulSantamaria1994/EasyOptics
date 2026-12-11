"""Integration tests for full-text chunk retrieval (#174, `SEC-004`)."""

from pathlib import Path

import pytest
import test_vector_retrieval_postgres as vector_tests
from sqlalchemy import Engine

from easyoptics.bootstrap import build_lexical_retriever, build_retire_use_case

pytestmark = pytest.mark.integration

# Reuse the database fixtures and corpus helper of the vector retrieval tests.
migrated_db = vector_tests.migrated_db
ingest_engine = vector_tests.ingest_engine
query_engine = vector_tests.query_engine
_publish_two_sources = vector_tests._publish_two_sources


def test_lexical_retrieval_ranks_published_chunks_and_hides_retired(
    tmp_path: Path, ingest_engine: Engine, query_engine: Engine
) -> None:
    _publish_two_sources(tmp_path, ingest_engine)
    retriever = build_lexical_retriever(query_engine, ts_config="english")

    # OR of the question lexemes: "guidance" matches both sources, while the
    # chunk that also matches "tear film" ranks first.
    results = retriever.retrieve("tear film guidance", top_k=10)
    assert {chunk.source_id for chunk in results} == {"src-a", "src-b"}
    assert results[0].source_id == "src-a"
    chunk_ids = [chunk.chunk_id for chunk in results]
    assert None not in chunk_ids and len(set(chunk_ids)) == len(chunk_ids)
    assert all(chunk.content for chunk in results)
    scores = [chunk.score or 0.0 for chunk in results]
    assert scores == sorted(scores, reverse=True)

    # Stop words only, quotes and backslashes: no lexemes, no SQL error.
    assert retriever.retrieve("the of and", top_k=5) == ()
    assert retriever.retrieve("patient's \\ 'tear'", top_k=5)[0].source_id == "src-a"

    build_retire_use_case(ingest_engine).execute(source_id="src-a")
    after = retriever.retrieve("tear film guidance", top_k=10)
    assert {chunk.source_id for chunk in after} == {"src-b"}


def test_lexical_retrieval_default_spanish_config_matches_english_corpus(
    tmp_path: Path, ingest_engine: Engine, query_engine: Engine
) -> None:
    _publish_two_sources(tmp_path, ingest_engine)
    retriever = build_lexical_retriever(query_engine)
    # English cognates share a stem under both configurations ("film").
    results = retriever.retrieve("¿Qué dice la guía sobre el film lagrimal?", top_k=5)
    assert results and results[0].source_id == "src-a"
