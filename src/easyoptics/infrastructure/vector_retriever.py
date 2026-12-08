"""Simple pgvector retriever for F4 evaluation (`easyoptics_query`, SEC-004)."""

from sqlalchemy import Engine, text

from easyoptics.domain.embeddings import EmbeddingModel
from easyoptics.domain.evaluation import RetrievedChunk
from easyoptics.infrastructure.embedding_repository import format_pgvector

_FIND_MODEL_BY_INFO_SQL = text(
    """
    SELECT id, dimensions
    FROM embedding_model
    WHERE provider = :provider AND name = :name AND version = :version
    """
)

_FIND_ACTIVE_MODEL_SQL = text(
    """
    SELECT id, dimensions
    FROM embedding_model
    WHERE status = 'active'
    """
)

_VECTOR_SEARCH_SQL = text(
    """
    SELECT c.source_id,
           c.section_path,
           c.page_start,
           c.page_end,
           1.0 - (ce.embedding <=> CAST(:query_embedding AS vector)) AS score
    FROM chunk_embedding ce
    JOIN chunk c ON c.id = ce.chunk_id
    JOIN document_version dv ON dv.id = c.document_version_id
    WHERE ce.embedding_model_id = :model_id
      AND c.status = 'published'
      AND dv.status = 'published'
      AND c.retired_at IS NULL
      AND dv.retired_at IS NULL
    ORDER BY ce.embedding <=> CAST(:query_embedding AS vector) ASC, c.id ASC
    LIMIT :top_k
    """
)


class PostgresVectorRetriever:
    """`ChunkRetriever` querying published chunks with `easyoptics_query`."""

    def __init__(
        self,
        engine: Engine,
        embedding_model: EmbeddingModel,
        *,
        use_active_model: bool = False,
    ) -> None:
        """Initialize the retriever with a read-only engine and embedding model."""
        self._engine = engine
        self._embedding_model = embedding_model
        self._use_active_model = use_active_model

    def _resolve_model_id(self) -> int:
        info = self._embedding_model.model_info
        with self._engine.connect() as conn:
            if self._use_active_model:
                row = conn.execute(_FIND_ACTIVE_MODEL_SQL).first()
                if row is None:
                    raise LookupError(
                        "No active embedding_model registered in database"
                    )
            else:
                row = conn.execute(
                    _FIND_MODEL_BY_INFO_SQL,
                    {
                        "provider": info.provider,
                        "name": info.name,
                        "version": info.version,
                    },
                ).first()
                if row is None:
                    raise LookupError(
                        f"Embedding model {info.provider}/{info.name}:{info.version} "
                        "is not registered in database"
                    )
        model_id, db_dims = int(row[0]), int(row[1])
        if db_dims != info.dimensions:
            raise ValueError(
                f"Registered model dimensions={db_dims} do not match "
                f"embedder dimensions={info.dimensions}"
            )
        return model_id

    def retrieve(self, query: str, *, top_k: int) -> tuple[RetrievedChunk, ...]:
        """Return top-k published chunks ordered by cosine similarity."""
        if top_k <= 0:
            raise ValueError("top_k must be a positive integer")
        if not query.strip():
            return ()

        model_id = self._resolve_model_id()
        vectors = self._embedding_model.embed([query])
        if len(vectors) != 1:
            raise ValueError(f"Expected 1 query embedding vector, got {len(vectors)}")
        query_literal = format_pgvector(vectors[0])

        with self._engine.connect() as conn:
            rows = conn.execute(
                _VECTOR_SEARCH_SQL,
                {
                    "model_id": model_id,
                    "query_embedding": query_literal,
                    "top_k": top_k,
                },
            ).all()

        return tuple(
            RetrievedChunk(
                source_id=str(row[0]),
                section_path=tuple(str(part) for part in (row[1] or ())),
                page_start=int(row[2]),
                page_end=int(row[3]),
                score=float(row[4]),
            )
            for row in rows
        )
