"""Integration tests for re-embedding and pgvector retrieval (`SEC-004`)."""

import hashlib
from collections.abc import Iterator, Sequence
from pathlib import Path
from typing import Any

import pytest
import yaml
from alembic import command
from alembic.config import Config
from conftest import INGEST_PASSWORD_VAR, QUERY_PASSWORD_VAR, required_env
from sqlalchemy import Engine, create_engine, make_url, text
from sqlalchemy.exc import ProgrammingError
from sqlalchemy.pool import NullPool

from easyoptics.bootstrap import (
    build_embed_corpus_use_case,
    build_ingest_use_case,
    build_publish_use_case,
    build_retire_use_case,
    build_review_use_case,
    build_validate_use_case,
    build_vector_retriever,
)
from easyoptics.domain.embeddings import EmbeddingModelInfo
from easyoptics.infrastructure.vector_retriever import (
    REFERENCE_HEADING_PATTERN,
    vector_search_sql,
)

pytestmark = pytest.mark.integration

QUERY_ROLE = "easyoptics_query"
INGEST_ROLE = "easyoptics_ingest"
# Revision before the migration that creates the HNSW index (#175).
BEFORE_HNSW_INDEX = "a77fc8d4288c"


def _simple_pdf(lines: list[tuple[str, int, str]]) -> bytes:
    stream_parts = ["BT"]
    y = 750
    for font_key, size, text_line in lines:
        escaped = (
            text_line.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
        )
        stream_parts.append(f"/{font_key} {size} Tf 1 0 0 1 72 {y} Tm ({escaped}) Tj")
        y -= max(size + 6, 16)
    stream_parts.append("ET")
    stream_bytes = "\n".join(stream_parts).encode("latin-1")

    objs = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [ 5 0 R ] /Count 1 >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
        b"/Resources << /Font << /F1 3 0 R /F2 4 0 R >> >> /Contents 6 0 R >>",
        f"<< /Length {len(stream_bytes)} >>\nstream\n".encode("ascii")
        + stream_bytes
        + b"\nendstream",
    ]
    buf = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for idx, body in enumerate(objs, start=1):
        offsets.append(len(buf))
        buf.extend(f"{idx} 0 obj\n".encode("ascii") + body + b"\nendobj\n")
    xref = len(buf)
    buf.extend(f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode("ascii"))
    for off in offsets[1:]:
        buf.extend(f"{off:010d} 00000 n \n".encode("ascii"))
    buf.extend(
        (
            f"trailer\n<< /Size {len(objs) + 1} /Root 1 0 R >>\n"
            f"startxref\n{xref}\n%%EOF\n"
        ).encode("ascii")
    )
    return bytes(buf)


def _write_manifest(path: Path, entries: list[tuple[str, bytes]]) -> None:
    sources: list[dict[str, Any]] = []
    for source_id, payload in entries:
        sources.append(
            {
                "id": source_id,
                "kind": "guideline",
                "title": f"Guideline {source_id}",
                "holder": "Society",
                "url": f"https://example.org/{source_id}.pdf",
                "license": "CC-BY-4.0",
                "license_url": "https://creativecommons.org/licenses/by/4.0/",
                "license_checked_at": "2026-12-03",
                "tdm_reservation": "none",
                "tdm_checked_at": "2026-12-03",
                "non_commercial": False,
                "language": "en",
                "sha256": hashlib.sha256(payload).hexdigest(),
                "downloaded_at": "2026-12-07",
            }
        )
    path.write_text(
        yaml.safe_dump({"sources": sources}, sort_keys=False),
        encoding="utf-8",
    )


class _DeterministicKeywordEmbedder:
    """Fake embedder encoding topic direction in a 3D vector."""

    def __init__(self, version: str = "v1") -> None:
        self._info = EmbeddingModelInfo(
            provider="ollama",
            name="fake-bge-m3",
            version=version,
            dimensions=3,
        )

    @property
    def model_info(self) -> EmbeddingModelInfo:
        return self._info

    def embed(self, texts: Sequence[str]) -> list[tuple[float, ...]]:
        vectors: list[tuple[float, ...]] = []
        for item in texts:
            lowered = item.casefold()
            if "tear" in lowered or "dry eye" in lowered:
                vectors.append((1.0, 0.0, 0.0))
            elif "myopia" in lowered:
                vectors.append((0.0, 1.0, 0.0))
            else:
                vectors.append((0.0, 0.0, 1.0))
        return vectors


@pytest.fixture
def migrated_db(alembic_config: Config, test_database_url: str) -> Iterator[str]:
    command.upgrade(alembic_config, "head")
    try:
        yield test_database_url
    finally:
        command.downgrade(alembic_config, "base")


@pytest.fixture
def ingest_engine(migrated_db: str) -> Iterator[Engine]:
    url = make_url(migrated_db).set(
        username=INGEST_ROLE, password=required_env(INGEST_PASSWORD_VAR)
    )
    engine = create_engine(url, poolclass=NullPool)
    yield engine
    engine.dispose()


@pytest.fixture
def query_engine(migrated_db: str) -> Iterator[Engine]:
    url = make_url(migrated_db).set(
        username=QUERY_ROLE, password=required_env(QUERY_PASSWORD_VAR)
    )
    engine = create_engine(url, poolclass=NullPool)
    yield engine
    engine.dispose()


def test_embed_existing_versions_and_vector_retrieve_published_only(
    tmp_path: Path,
    ingest_engine: Engine,
    query_engine: Engine,
) -> None:
    data_dir = tmp_path / "data"
    data_dir.mkdir()
    pdf_a = _simple_pdf(
        [
            ("F2", 18, "1. Tear Film"),
            ("F1", 12, "Dry eye and tear film osmolarity guidance."),
        ]
    )
    pdf_b = _simple_pdf(
        [
            ("F2", 18, "1. Myopia Control"),
            ("F1", 12, "Myopia progression management in children."),
        ]
    )
    (data_dir / "src-published.pdf").write_bytes(pdf_a)
    (data_dir / "src-staging.pdf").write_bytes(pdf_b)
    manifest_path = data_dir / "sources.manifest.yaml"
    _write_manifest(
        manifest_path,
        [("src-published", pdf_a), ("src-staging", pdf_b)],
    )

    # Step 1: ingest without embeddings (as in F3) and publish only src-published.
    ingest_uc = build_ingest_use_case(ingest_engine, embedding_model=None)
    ingest_report = ingest_uc.execute(data_dir=data_dir, manifest_path=manifest_path)
    assert ingest_report.ingested_count == 2

    val_uc = build_validate_use_case(ingest_engine)
    val_uc.execute(manifest_path=manifest_path, source_id="src-published")
    build_review_use_case(ingest_engine).approve(source_id="src-published")
    build_publish_use_case(ingest_engine).publish(source_id="src-published")

    # Step 2: embed existing versions with model v1 (activated) and v2 (activated).
    embedder_v1 = _DeterministicKeywordEmbedder(version="v1")
    embed_uc_v1 = build_embed_corpus_use_case(
        ingest_engine, embedding_model=embedder_v1
    )
    summary_v1 = embed_uc_v1.execute(activate=True)
    assert summary_v1.versions_processed == 2
    assert summary_v1.total_generated >= 2
    assert summary_v1.activated is True

    # Idempotent re-run does nothing new.
    summary_v1_repeat = embed_uc_v1.execute()
    assert summary_v1_repeat.total_generated == 0

    embedder_v2 = _DeterministicKeywordEmbedder(version="v2")
    summary_v2 = build_embed_corpus_use_case(
        ingest_engine, embedding_model=embedder_v2
    ).execute(activate=True)
    assert summary_v2.activated is True

    with query_engine.connect() as conn:
        statuses = {
            row[0]: row[1]
            for row in conn.execute(
                text("SELECT version, status FROM embedding_model")
            ).all()
        }
    assert statuses == {"v1": "retired", "v2": "active"}

    # Step 3: vector retrieval with easyoptics_query returns only published chunks.
    retriever = build_vector_retriever(
        query_engine, embedding_model=embedder_v2, use_active_model=True
    )
    results = retriever.retrieve("dry eye tear film", top_k=5)
    assert len(results) >= 1
    assert all(chunk.source_id == "src-published" for chunk in results)
    assert results[0].score is not None and results[0].score > 0.9

    # Step 4: retiring src-published hides it from vector retrieval immediately.
    build_retire_use_case(ingest_engine).execute(source_id="src-published")
    assert retriever.retrieve("dry eye tear film", top_k=5) == ()

    # Step 5: confirm SEC-004 read-only enforcement on easyoptics_query.
    with pytest.raises(ProgrammingError):
        with query_engine.begin() as conn:
            conn.execute(
                text(
                    "UPDATE embedding_model SET status = 'retired' WHERE version = 'v2'"
                )
            )


def _publish_two_sources(tmp_path: Path, ingest_engine: Engine) -> None:
    data_dir = tmp_path / "data"
    data_dir.mkdir()
    pdf_a = _simple_pdf(
        [("F2", 18, "1. Tear Film"), ("F1", 12, "Dry eye and tear film guidance.")]
    )
    pdf_b = _simple_pdf(
        [("F2", 18, "1. Myopia Control"), ("F1", 12, "Myopia management guidance.")]
    )
    (data_dir / "src-a.pdf").write_bytes(pdf_a)
    (data_dir / "src-b.pdf").write_bytes(pdf_b)
    manifest_path = data_dir / "sources.manifest.yaml"
    _write_manifest(manifest_path, [("src-a", pdf_a), ("src-b", pdf_b)])
    build_ingest_use_case(ingest_engine, embedding_model=None).execute(
        data_dir=data_dir, manifest_path=manifest_path
    )
    build_validate_use_case(ingest_engine).execute(manifest_path=manifest_path)
    for source_id in ("src-a", "src-b"):
        build_review_use_case(ingest_engine).approve(source_id=source_id)
        build_publish_use_case(ingest_engine).publish(source_id=source_id)


def test_hnsw_index_of_active_model_is_created_used_and_scoped(
    tmp_path: Path,
    alembic_config: Config,
    ingest_engine: Engine,
    query_engine: Engine,
) -> None:
    _publish_two_sources(tmp_path, ingest_engine)
    for version in ("v1", "v2"):
        build_embed_corpus_use_case(
            ingest_engine, embedding_model=_DeterministicKeywordEmbedder(version)
        ).execute(activate=True)

    # The head migration ran before any model existed, so it created no index.
    # Re-running it with v2 active creates the index of v2 only (#175).
    command.downgrade(alembic_config, BEFORE_HNSW_INDEX)
    command.upgrade(alembic_config, "head")

    with query_engine.connect() as conn:
        v2_id = conn.execute(
            text("SELECT id FROM embedding_model WHERE status = 'active'")
        ).scalar_one()
        indexes = (
            conn.execute(
                text(
                    "SELECT indexname FROM pg_indexes "
                    "WHERE indexname LIKE 'ix_chunk_embedding_hnsw_model_%'"
                )
            )
            .scalars()
            .all()
        )
        published_chunks = conn.execute(
            text("SELECT count(*) FROM chunk WHERE status = 'published'")
        ).scalar_one()
    index_name = f"ix_chunk_embedding_hnsw_model_{v2_id}"
    assert indexes == [index_name]

    with query_engine.begin() as conn:
        conn.execute(text("SET LOCAL enable_seqscan = off"))
        plan = "\n".join(
            conn.execute(
                text(f"EXPLAIN {vector_search_sql(3).text}"),
                {
                    "query_embedding": "[1,0,0]",
                    "model_id": v2_id,
                    "top_k": 5,
                    "reference_heading": REFERENCE_HEADING_PATTERN,
                },
            ).scalars()
        )
    assert index_name in plan

    # Only vectors of the active model: each published chunk appears once even
    # though v1 stored a vector for every chunk too.
    retriever = build_vector_retriever(
        query_engine,
        embedding_model=_DeterministicKeywordEmbedder("v2"),
        use_active_model=True,
    )
    results = retriever.retrieve("dry eye tear film", top_k=50)
    assert len(results) == published_chunks
    assert len({chunk.chunk_id for chunk in results} - {None}) == published_chunks
    assert all(chunk.content for chunk in results)
    assert results[0].source_id == "src-a"
    scores = [chunk.score or 0.0 for chunk in results]
    assert all(chunk.score is not None for chunk in results)
    assert scores == sorted(scores, reverse=True)

    command.downgrade(alembic_config, BEFORE_HNSW_INDEX)
    with query_engine.connect() as conn:
        remaining = conn.execute(
            text(
                "SELECT count(*) FROM pg_indexes "
                "WHERE indexname LIKE 'ix_chunk_embedding_hnsw_model_%'"
            )
        ).scalar_one()
    assert remaining == 0


def test_vector_retrieval_skips_reference_lists(
    tmp_path: Path, ingest_engine: Engine, query_engine: Engine
) -> None:
    data_dir = tmp_path / "data"
    data_dir.mkdir()
    pdf_text = _simple_pdf(
        [("F2", 18, "1. Tear Film"), ("F1", 12, "Dry eye and tear film guidance.")]
    )
    pdf_refs = _simple_pdf(
        [
            ("F2", 18, "1. References"),
            ("F1", 12, "Smith J. Dry eye and the tear film. 2020."),
        ]
    )
    (data_dir / "src-text.pdf").write_bytes(pdf_text)
    (data_dir / "src-refs.pdf").write_bytes(pdf_refs)
    manifest_path = data_dir / "sources.manifest.yaml"
    _write_manifest(manifest_path, [("src-text", pdf_text), ("src-refs", pdf_refs)])
    build_ingest_use_case(ingest_engine, embedding_model=None).execute(
        data_dir=data_dir, manifest_path=manifest_path
    )
    build_validate_use_case(ingest_engine).execute(manifest_path=manifest_path)
    for source_id in ("src-text", "src-refs"):
        build_review_use_case(ingest_engine).approve(source_id=source_id)
        build_publish_use_case(ingest_engine).publish(source_id=source_id)
    build_embed_corpus_use_case(
        ingest_engine, embedding_model=_DeterministicKeywordEmbedder()
    ).execute(activate=True)
    with query_engine.connect() as conn:
        paths = [
            list(path)
            for path in conn.execute(
                text("SELECT section_path FROM chunk WHERE status = 'published'")
            ).scalars()
        ]
    assert ["1. References"] in paths

    retriever = build_vector_retriever(
        query_engine,
        embedding_model=_DeterministicKeywordEmbedder(),
        use_active_model=True,
    )
    results = retriever.retrieve("dry eye tear film", top_k=5)

    # Both chunks have the same vector; only the reference list is left out.
    assert [chunk.source_id for chunk in results] == ["src-text"]
