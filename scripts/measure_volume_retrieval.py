"""Measure vector retrieval latency on the volume database (#258).

Runs sequential retrieve() calls like the API: real embedding time through Ollama,
synthetic query vectors from the volume generator distribution, and vector search
with the active model via `easyoptics_query`. Reports JSON on stdout; exit code 0
only when every pass of both data states meets NFR-006 (p95 at most 1 s) and each
query returns `top_k` chunks.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import sys
import time
from collections.abc import Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import generate_volume_data as gvd
import psycopg
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine, make_url
from sqlalchemy.pool import NullPool

from easyoptics.application.answering import DEFAULT_ANSWER_TOP_K
from easyoptics.application.evaluation import nearest_rank_p95
from easyoptics.bootstrap import (
    QUERY_DB_ENV_VAR,
    build_embedding_model_from_env,
    build_vector_retriever,
    load_query_database_url,
)
from easyoptics.domain.embeddings import EmbeddingModel, EmbeddingModelInfo
from easyoptics.domain.golden_dataset import QuestionCategory
from easyoptics.infrastructure.embedding_repository import format_pgvector
from easyoptics.infrastructure.golden_dataset import load_repo_golden_dataset
from easyoptics.infrastructure.vector_retriever import (
    HNSW_EF_SEARCH,
    HNSW_ITERATIVE_SCAN,
    REFERENCE_HEADING_PATTERN,
    vector_search_sql,
)

REPO_ROOT = Path(__file__).resolve().parents[1]
PASSES = 5
QUERIES_PER_PASS = 300
QUERY_VECTOR_BASE_INDEX = 1_000
RETRIEVAL_P95_LIMIT_MS = 1_000.0  # NFR-006
STATE_ALL_CURRENT = "all_current"
STATE_PARTIALLY_RETIRED = "partially_retired"


@dataclass(frozen=True, slots=True)
class PassMetrics:
    """Latency samples for one pass of queries."""

    total_ms: list[float]
    embedding_ms: list[float]
    min_result_count: int


def nearest_rank_p50(values: Sequence[float]) -> float | None:
    """Nearest-rank median, or ``None`` when empty."""
    if not values:
        return None
    ordered = sorted(values)
    index = math.ceil(0.50 * len(ordered)) - 1
    return round(ordered[index], 3)


def volume_query_environ(environ: Mapping[str, str], volume_url: str) -> dict[str, str]:
    """Point ``DATABASE_URL`` at the volume host while keeping role passwords."""
    merged = dict(environ)
    merged[gvd.DATABASE_URL_VAR] = volume_url
    return merged


def _conninfo(url: str) -> str:
    return (
        make_url(url).set(drivername="postgresql").render_as_string(hide_password=False)
    )


def restore_published_documents(
    conn: psycopg.Connection[tuple[object, ...]],
) -> None:
    """Publish every document left retired by a previous run (CB-02)."""
    conn.execute(
        """
        UPDATE document_version
        SET status = 'published', retired_at = NULL
        WHERE status = 'retired' OR retired_at IS NOT NULL
        """
    )


def validate_prechecks(counts: gvd.Counts, *, documents: int, chunks: int) -> None:
    """Refuse to measure when counts or the HNSW index do not match (CB-01)."""
    expected = (documents, chunks, chunks, True)
    found = (
        counts.documents,
        counts.chunks,
        counts.embeddings,
        counts.index_present,
    )
    if found != expected:
        raise gvd.VolumeError(
            "The volume counts or the HNSW index do not match the request."
        )


def uses_hnsw_index(engine: Engine, *, model_id: int, dimensions: int) -> bool:
    """Return whether ``EXPLAIN`` shows the HNSW index for the vector search."""
    sample = format_pgvector((1.0,) + (0.0,) * (dimensions - 1))
    with engine.begin() as conn:
        conn.execute(text("SET LOCAL enable_seqscan = off"))
        plan = "\n".join(
            conn.execute(
                text(f"EXPLAIN {vector_search_sql(dimensions).text}"),
                {
                    "query_embedding": sample,
                    "model_id": model_id,
                    "top_k": DEFAULT_ANSWER_TOP_K,
                    "reference_heading": REFERENCE_HEADING_PATTERN,
                },
            ).scalars()
        )
    index_marker = f"{gvd.INDEX_PREFIX}{model_id}"
    return index_marker in plan


def read_active_model(engine: Engine) -> tuple[int, int]:
    """Return the active embedding model id and its dimensions."""
    with engine.connect() as conn:
        row = conn.execute(
            text("SELECT id, dimensions FROM embedding_model WHERE status = 'active'")
        ).first()
    if row is None:
        raise gvd.VolumeError("No active embedding model is registered.")
    return int(row[0]), int(row[1])


def read_runtime_metadata(engine: Engine, *, dimensions: int) -> dict[str, Any]:
    """Read PostgreSQL, pgvector and HNSW settings on a fresh query session."""
    if isinstance(dimensions, bool) or not isinstance(dimensions, int):
        raise TypeError("dimensions must be an integer")
    if dimensions <= 0:
        raise ValueError("dimensions must be a positive integer")
    vector_type = f"vector({dimensions})"
    with engine.connect() as conn:
        postgres_version = conn.execute(text("SHOW server_version")).scalar_one()
        pgvector_row = conn.execute(
            text("SELECT extversion FROM pg_extension WHERE extname = 'vector'")
        ).first()
        # CB-04: hnsw.* GUCs exist only after this session has used the vector type.
        conn.execute(text(f"SELECT NULL::{vector_type}"))  # nosec B608
        ef_search = conn.execute(text("SHOW hnsw.ef_search")).scalar_one()
        iterative_scan = conn.execute(text("SHOW hnsw.iterative_scan")).scalar_one()
        max_scan = conn.execute(text("SHOW hnsw.max_scan_tuples")).scalar_one()
    pgvector_version = None if pgvector_row is None else str(pgvector_row[0])
    return {
        "postgresql_server_version": str(postgres_version),
        "pgvector_version": pgvector_version,
        "hnsw": {
            "ef_search": str(ef_search),
            "iterative_scan": str(iterative_scan),
            "max_scan_tuples": str(max_scan),
        },
    }


def guide_questions(repo_root: Path) -> list[str]:
    """Return golden ``guides`` questions for embedding timing."""
    dataset = load_repo_golden_dataset(repo_root)
    return [
        question.question
        for question in dataset.questions
        if question.category is QuestionCategory.GUIDES
    ]


def question_schedule(questions: Sequence[str], count: int) -> list[str]:
    """Rotate guide questions to cover ``count`` retrieve calls."""
    if not questions:
        raise gvd.VolumeError("No guide questions in the golden dataset.")
    return [questions[index % len(questions)] for index in range(count)]


def precompute_query_vectors(
    seed: int, *, base_document_index: int, count: int
) -> list[tuple[float, ...]]:
    """Build synthetic query vectors distinct from stored document vectors."""
    corpus = gvd.corpus_direction(seed)
    vectors: list[tuple[float, ...]] = []
    for offset in range(count):
        document_index = base_document_index + offset
        vector = next(gvd.document_vectors(seed, document_index, [0], corpus))
        vectors.append(tuple(vector))
    return vectors


class VolumeQueryEmbedder:
    """Times real embeddings but searches with synthetic query vectors."""

    def __init__(
        self,
        inner: EmbeddingModel,
        vectors: Iterator[tuple[float, ...]],
    ) -> None:
        """Keep the real embedder and the synthetic vectors to return."""
        self._inner = inner
        self._vectors = vectors
        self._last_embedding_ms: float | None = None

    @property
    def model_info(self) -> EmbeddingModelInfo:
        """Match the synthetic model stored in the volume database."""
        return EmbeddingModelInfo(
            provider=gvd.MODEL_PROVIDER,
            name=gvd.MODEL_NAME,
            version=gvd.MODEL_VERSION,
            dimensions=gvd.EMBEDDING_DIMENSIONS,
        )

    def take_embedding_ms(self) -> float:
        """Return the duration of the last ``embed`` call, then clear it."""
        value = 0.0 if self._last_embedding_ms is None else self._last_embedding_ms
        self._last_embedding_ms = None
        return value

    def embed(self, texts: Sequence[str]) -> list[tuple[float, ...]]:
        """Time the real embedding call and return the next synthetic vector."""
        start = time.perf_counter()
        self._inner.embed(texts)
        elapsed_ms = max(0.0, (time.perf_counter() - start) * 1000.0)
        self._last_embedding_ms = elapsed_ms
        try:
            return [next(self._vectors) for _ in texts]
        except StopIteration as error:
            raise gvd.VolumeError("Ran out of precomputed query vectors.") from error


@contextmanager
def retired_documents(
    conn: psycopg.Connection[tuple[object, ...]],
) -> Iterator[None]:
    """Retire 67.4 % of documents for the second state; always restore (RF-05)."""
    restore_published_documents(conn)
    conn.execute(
        """
        UPDATE document_version
        SET status = 'retired', retired_at = now()
        WHERE id % 100 >= 32 AND status = 'published'
        """
    )
    conn.execute("ANALYZE document_version")
    conn.commit()
    try:
        yield
    finally:
        restore_published_documents(conn)
        conn.execute("ANALYZE document_version")
        conn.commit()


def summarize_pass(metrics: PassMetrics) -> dict[str, Any]:
    """Turn raw samples into the JSON fields required by RF-06."""
    return {
        "queries": len(metrics.total_ms),
        "total_ms": {
            "p50": nearest_rank_p50(metrics.total_ms),
            "p95": nearest_rank_p95(metrics.total_ms),
            "max": round(max(metrics.total_ms), 3) if metrics.total_ms else None,
        },
        "embedding_ms": {
            "p95": nearest_rank_p95(metrics.embedding_ms),
        },
        "min_result_count": metrics.min_result_count,
    }


def pass_meets_targets(summary: dict[str, Any], *, top_k: int) -> bool:
    """Whether one pass satisfies NFR-006 and the top-k contract (RF-07)."""
    total = summary["total_ms"]
    p95 = total["p95"]
    if p95 is None or p95 > RETRIEVAL_P95_LIMIT_MS:
        return False
    min_results = summary["min_result_count"]
    return isinstance(min_results, int) and min_results >= top_k


def measure_passes(
    engine: Engine,
    inner: EmbeddingModel,
    questions: Sequence[str],
    vectors: Sequence[tuple[float, ...]],
    *,
    top_k: int,
) -> tuple[list[dict[str, Any]], bool]:
    """Run five passes of sequential retrieves; return summaries and success."""
    needed = PASSES * QUERIES_PER_PASS
    if len(vectors) < needed:
        raise gvd.VolumeError("Not enough query vectors for the measurement.")

    summaries: list[dict[str, Any]] = []
    all_passed = True
    offset = 0
    for pass_number in range(1, PASSES + 1):
        totals: list[float] = []
        embeddings: list[float] = []
        min_results = top_k
        vector_slice = vectors[offset : offset + QUERIES_PER_PASS]
        embedder = VolumeQueryEmbedder(inner, iter(vector_slice))
        retriever = build_vector_retriever(
            engine, embedding_model=embedder, use_active_model=True
        )
        for query_index in range(QUERIES_PER_PASS):
            question = questions[offset + query_index]
            start = time.perf_counter()
            chunks = retriever.retrieve(question, top_k=top_k)
            totals.append(max(0.0, (time.perf_counter() - start) * 1000.0))
            embeddings.append(embedder.take_embedding_ms())
            min_results = min(min_results, len(chunks))
        offset += QUERIES_PER_PASS
        metrics = PassMetrics(
            total_ms=totals, embedding_ms=embeddings, min_result_count=min_results
        )
        summary = summarize_pass(metrics)
        summary["pass"] = pass_number
        summaries.append(summary)
        all_passed = all_passed and pass_meets_targets(summary, top_k=top_k)
    return summaries, all_passed


def measure_state(
    engine: Engine,
    inner: EmbeddingModel,
    questions: Sequence[str],
    *,
    seed: int,
    vector_base_index: int,
    top_k: int,
) -> tuple[dict[str, Any], bool]:
    """Measure one data state and return its JSON block and pass/fail."""
    needed = PASSES * QUERIES_PER_PASS
    vectors = precompute_query_vectors(
        seed,
        base_document_index=vector_base_index,
        count=needed,
    )
    scheduled = question_schedule(questions, needed)
    passes, passed = measure_passes(engine, inner, scheduled, vectors, top_k=top_k)
    return {"passes": passes}, passed


def run(
    documents: int,
    chunks: int,
    seed: int,
    env: Mapping[str, str],
    *,
    repo_root: Path = REPO_ROOT,
) -> tuple[dict[str, Any], int]:
    """Run the measurement and return the report and exit code."""
    gvd.check_volume(documents, chunks)
    volume_url = gvd.check_target(env)
    query_env = volume_query_environ(env, volume_url)
    inner = build_embedding_model_from_env(query_env)
    if inner is None:
        raise gvd.VolumeError(
            "EASYOPTICS_EMBEDDING_MODEL is not set; configure Ollama first."
        )
    if not query_env.get(QUERY_DB_ENV_VAR):
        raise gvd.VolumeError(
            f"{QUERY_DB_ENV_VAR} is not set; configure the query role first."
        )

    questions = guide_questions(repo_root)
    query_engine = create_engine(
        load_query_database_url(query_env),
        poolclass=NullPool,
        pool_pre_ping=True,
    )

    try:
        with psycopg.connect(_conninfo(volume_url)) as owner:
            restore_published_documents(owner)
            owner.commit()
            counts = gvd.read_counts(owner)
            validate_prechecks(counts, documents=documents, chunks=chunks)

        model_id, dimensions = read_active_model(query_engine)
        if not uses_hnsw_index(query_engine, model_id=model_id, dimensions=dimensions):
            raise gvd.VolumeError("EXPLAIN does not use the HNSW index (CB-01).")

        warmup_vectors = precompute_query_vectors(
            seed, base_document_index=QUERY_VECTOR_BASE_INDEX, count=1
        )
        warmup_questions = question_schedule(questions, 1)
        warmup_embedder = VolumeQueryEmbedder(inner, iter(warmup_vectors))
        warmup_retriever = build_vector_retriever(
            query_engine, embedding_model=warmup_embedder, use_active_model=True
        )
        warmup_retriever.retrieve(warmup_questions[0], top_k=DEFAULT_ANSWER_TOP_K)
        runtime_meta = read_runtime_metadata(query_engine, dimensions=dimensions)

        states_report: dict[str, Any] = {}
        overall_passed = True

        with psycopg.connect(_conninfo(volume_url)) as owner:
            passes_block, passed = measure_state(
                query_engine,
                inner,
                questions,
                seed=seed,
                vector_base_index=QUERY_VECTOR_BASE_INDEX + 1,
                top_k=DEFAULT_ANSWER_TOP_K,
            )
            states_report[STATE_ALL_CURRENT] = passes_block
            overall_passed = overall_passed and passed

            with retired_documents(owner):
                retired_base = QUERY_VECTOR_BASE_INDEX + 1 + PASSES * QUERIES_PER_PASS
                retired_block, retired_passed = measure_state(
                    query_engine,
                    inner,
                    questions,
                    seed=seed,
                    vector_base_index=retired_base,
                    top_k=DEFAULT_ANSWER_TOP_K,
                )
                states_report[STATE_PARTIALLY_RETIRED] = retired_block
                overall_passed = overall_passed and retired_passed

        report: dict[str, Any] = {
            "seed": seed,
            "documents": documents,
            "chunks": chunks,
            "top_k": DEFAULT_ANSWER_TOP_K,
            "retrieval_p95_limit_ms": RETRIEVAL_P95_LIMIT_MS,
            "embedding_model": {
                "provider": inner.model_info.provider,
                "name": inner.model_info.name,
                "version": inner.model_info.version,
                "dimensions": inner.model_info.dimensions,
            },
            "vector_search": {
                "hnsw_ef_search": HNSW_EF_SEARCH,
                "hnsw_iterative_scan": HNSW_ITERATIVE_SCAN,
            },
            "active_model_id": model_id,
            **runtime_meta,
            "states": states_report,
            "passed": overall_passed,
        }
        return report, 0 if overall_passed else 1
    finally:
        query_engine.dispose()


def build_parser() -> argparse.ArgumentParser:
    """Return the command-line parser."""
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--documents", type=int, default=gvd.DEFAULT_DOCUMENTS)
    parser.add_argument("--chunks", type=int, default=gvd.DEFAULT_CHUNKS)
    parser.add_argument("--seed", type=int, default=gvd.DEFAULT_SEED)
    return parser


def main(
    argv: Sequence[str] | None = None, env: Mapping[str, str] | None = None
) -> int:
    """Run the script; return the exit code."""
    environment = os.environ if env is None else env
    args = build_parser().parse_args(argv)
    try:
        report, code = run(args.documents, args.chunks, args.seed, environment)
        print(json.dumps(report, indent=2, sort_keys=True))
        return code
    except gvd.VolumeError as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    except SystemExit as error:
        message = str(error)
        if message:
            print(f"error: {message}", file=sys.stderr)
        return 1
    except Exception as error:
        print(
            f"error: {type(error).__name__}: {gvd.redact(str(error), environment)}",
            file=sys.stderr,
        )
        return 1


if __name__ == "__main__":
    sys.exit(main())
