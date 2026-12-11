"""PostgreSQL repository for versioned `embedding_model` and `chunk_embedding`."""

from collections.abc import Sequence

from sqlalchemy import Engine, text

from easyoptics.domain.embeddings import (
    ChunkForEmbedding,
    DocumentVersionTarget,
    EmbeddingModelInfo,
    EmbeddingModelStatus,
    GeneratedChunkEmbedding,
)

_FIND_MODEL_SQL = text(
    """
    SELECT id, dimensions
    FROM embedding_model
    WHERE provider = :provider AND name = :name AND version = :version
    """
)

_INSERT_MODEL_SQL = text(
    """
    INSERT INTO embedding_model (
        provider, name, version, dimensions, status, activated_at
    ) VALUES (
        :provider, :name, :version, :dimensions, :status,
        CASE WHEN :status = 'active' THEN now() ELSE NULL END
    )
    RETURNING id
    """
)

_COPY_REUSABLE_SQL = text(
    """
    INSERT INTO chunk_embedding (
        chunk_id, embedding_model_id, embedding, content_hash, generated_at
    )
    SELECT DISTINCT ON (new_c.id)
        new_c.id,
        prev_ce.embedding_model_id,
        prev_ce.embedding,
        prev_ce.content_hash,
        prev_ce.generated_at
    FROM chunk new_c
    JOIN chunk prev_c
        ON prev_c.source_id = :source_id
       AND prev_c.content_hash = new_c.content_hash
       AND prev_c.id <> new_c.id
    JOIN chunk_embedding prev_ce
        ON prev_ce.chunk_id = prev_c.id
       AND prev_ce.embedding_model_id = :model_id
       AND prev_ce.content_hash = new_c.content_hash
    LEFT JOIN chunk_embedding existing_ce
        ON existing_ce.chunk_id = new_c.id
       AND existing_ce.embedding_model_id = :model_id
    WHERE new_c.document_version_id = :document_version_id
      AND existing_ce.chunk_id IS NULL
    ORDER BY new_c.id, prev_ce.generated_at DESC
    """
)

_LIST_MISSING_SQL = text(
    """
    SELECT c.id, c.content, c.content_hash
    FROM chunk c
    LEFT JOIN chunk_embedding ce
        ON ce.chunk_id = c.id AND ce.embedding_model_id = :model_id
    WHERE c.document_version_id = :document_version_id
      AND (ce.chunk_id IS NULL OR ce.content_hash <> c.content_hash)
    ORDER BY c.chunk_index
    """
)

_UPSERT_EMBEDDING_SQL = text(
    """
    INSERT INTO chunk_embedding (
        chunk_id, embedding_model_id, embedding, content_hash, generated_at
    ) VALUES (
        :chunk_id, :model_id, CAST(:embedding AS vector), :content_hash, now()
    )
    ON CONFLICT (chunk_id, embedding_model_id) DO UPDATE SET
        embedding = EXCLUDED.embedding,
        content_hash = EXCLUDED.content_hash,
        generated_at = now()
    """
)

_RETIRE_ACTIVE_MODELS_SQL = text(
    """
    UPDATE embedding_model
    SET status = 'retired', retired_at = now()
    WHERE status = 'active' AND id <> :model_id
    """
)

_ACTIVATE_MODEL_SQL = text(
    """
    UPDATE embedding_model
    SET status = 'active',
        activated_at = COALESCE(activated_at, now()),
        retired_at = NULL
    WHERE id = :model_id
    """
)

_LIST_DOCUMENT_VERSIONS_SQL = text(
    """
    SELECT id, source_id, status
    FROM document_version
    WHERE status = ANY(:statuses)
      AND retired_at IS NULL
      AND (CAST(:source_id AS text) IS NULL OR source_id = :source_id)
    ORDER BY id ASC
    """
)


def format_pgvector(vector: Sequence[float]) -> str:
    """Format a sequence of floats as a PostgreSQL `vector` literal."""
    return "[" + ",".join(repr(float(value)) for value in vector) + "]"


class PostgresEmbeddingRepository:
    """PostgreSQL implementation of `EmbeddingRepository` (`easyoptics_ingest`)."""

    def __init__(self, engine: Engine) -> None:
        """Initialize the repository with a SQLAlchemy engine."""
        self._engine = engine

    def ensure_model(
        self,
        info: EmbeddingModelInfo,
        *,
        status: EmbeddingModelStatus = EmbeddingModelStatus.BUILDING,
    ) -> int:
        """Return `embedding_model.id` for `info`, inserting it if absent."""
        params = {
            "provider": info.provider,
            "name": info.name,
            "version": info.version,
        }
        with self._engine.begin() as conn:
            row = conn.execute(_FIND_MODEL_SQL, params).first()
            if row is not None:
                model_id, existing_dims = int(row[0]), int(row[1])
                if existing_dims != info.dimensions:
                    raise ValueError(
                        f"Registered model {info.provider}/{info.name}:{info.version} "
                        f"has dimensions={existing_dims}, expected {info.dimensions}"
                    )
                return model_id

            inserted_id = conn.execute(
                _INSERT_MODEL_SQL,
                {
                    **params,
                    "dimensions": info.dimensions,
                    "status": status.value,
                },
            ).scalar_one()
        return int(inserted_id)

    def copy_reusable_embeddings(
        self,
        source_id: str,
        document_version_id: int,
        model_id: int,
    ) -> int:
        """Reuse prior vectors from `source_id` with matching `content_hash`."""
        with self._engine.begin() as conn:
            result = conn.execute(
                _COPY_REUSABLE_SQL,
                {
                    "source_id": source_id,
                    "document_version_id": document_version_id,
                    "model_id": model_id,
                },
            )
        return max(int(result.rowcount or 0), 0)

    def list_chunks_needing_embeddings(
        self,
        document_version_id: int,
        model_id: int,
    ) -> tuple[ChunkForEmbedding, ...]:
        """Return chunks lacking an up-to-date vector for `model_id`."""
        with self._engine.connect() as conn:
            rows = conn.execute(
                _LIST_MISSING_SQL,
                {
                    "document_version_id": document_version_id,
                    "model_id": model_id,
                },
            ).all()
        return tuple(
            ChunkForEmbedding(
                chunk_id=int(row[0]),
                content=str(row[1]),
                content_hash=str(row[2]),
            )
            for row in rows
        )

    def save_chunk_embeddings(
        self,
        model_id: int,
        items: Sequence[GeneratedChunkEmbedding],
    ) -> int:
        """Persist generated embeddings with `content_hash` and timestamp."""
        if not items:
            return 0
        with self._engine.begin() as conn:
            conn.execute(
                _UPSERT_EMBEDDING_SQL,
                [
                    {
                        "chunk_id": item.chunk_id,
                        "model_id": model_id,
                        "embedding": format_pgvector(item.embedding),
                        "content_hash": item.content_hash,
                    }
                    for item in items
                ],
            )
        return len(items)

    def list_document_versions(
        self,
        *,
        source_id: str | None = None,
        statuses: Sequence[str] | None = None,
    ) -> tuple[DocumentVersionTarget, ...]:
        """Return matching `document_version` rows ordered by id."""
        target_statuses = tuple(
            statuses
            if statuses is not None
            else ("staging", "validated", "reviewed", "published")
        )
        if not target_statuses:
            return ()
        with self._engine.connect() as conn:
            rows = conn.execute(
                _LIST_DOCUMENT_VERSIONS_SQL,
                {"statuses": list(target_statuses), "source_id": source_id},
            ).all()
        return tuple(
            DocumentVersionTarget(
                document_version_id=int(row[0]),
                source_id=str(row[1]),
                status=str(row[2]),
            )
            for row in rows
        )

    def activate_model(self, model_id: int) -> None:
        """Retire any prior active model and mark `model_id` as `active`."""
        with self._engine.begin() as conn:
            conn.execute(_RETIRE_ACTIVE_MODELS_SQL, {"model_id": model_id})
            result = conn.execute(_ACTIVATE_MODEL_SQL, {"model_id": model_id})
            if not result.rowcount:
                raise ValueError(f"Embedding model id={model_id} not found")
