"""Simple pgvector retriever for F4 evaluation (`easyoptics_query`, SEC-004)."""

from sqlalchemy import Engine, TextClause, text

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

# HNSW query parameters (pgvector 0.8.7 README, "Query Options" and "Iterative
# Index Scans"; decisions of #175). `strict_order` keeps exact distance order
# while the status filters are applied.
HNSW_EF_SEARCH = 40
HNSW_ITERATIVE_SCAN = "strict_order"

# Reference lists never answer a question and took 61 of the 420 top-5 slots of
# the golden `guides` questions (#216). PostgreSQL regular expression, matched
# case-insensitively against each heading of a chunk's section path.
REFERENCE_HEADING_PATTERN = r"^(\d+\.?\s+)?(references|bibliography)$"

_SET_HNSW_OPTIONS_SQL = text(
    """
    SELECT set_config('hnsw.ef_search', :ef_search, true),
           set_config('hnsw.iterative_scan', :iterative_scan, true)
    """
)


_VECTOR_SEARCH_TEMPLATE = """
        SELECT c.id,
               c.source_id,
               c.section_path,
               c.page_start,
               c.page_end,
               c.content,
               1.0 - (ce.embedding::{vector_type}
                      <=> CAST(:query_embedding AS {vector_type})) AS score
        FROM chunk_embedding ce
        JOIN chunk c ON c.id = ce.chunk_id
        JOIN document_version dv ON dv.id = c.document_version_id
        WHERE ce.embedding_model_id = :model_id
          AND c.status = 'published'
          AND dv.status = 'published'
          AND c.retired_at IS NULL
          AND dv.retired_at IS NULL
          AND NOT EXISTS (
              SELECT 1 FROM unnest(c.section_path) AS heading
              WHERE heading ~* :reference_heading
          )
        ORDER BY ce.embedding::{vector_type} <=> CAST(:query_embedding AS {vector_type})
        LIMIT :top_k
        """


def vector_search_sql(dimensions: int) -> TextClause:
    """Vector search over the HNSW expression index of a model (#175).

    The index is on `embedding::vector(<dimensions>)` and a cast type modifier
    cannot be a bind parameter, so the dimension is written into the SQL. It comes
    only from `embedding_model.dimensions` and is validated here as a positive
    integer; every other value, including the query vector, stays a bind
    parameter (article IV). Ordering is by distance only, so the index provides it.
    """
    if isinstance(dimensions, bool) or not isinstance(dimensions, int):
        raise TypeError("dimensions must be an integer")
    if dimensions <= 0:
        raise ValueError("dimensions must be a positive integer")
    vector_type = f"vector({dimensions})"
    # Only the validated integer above is formatted in; values are bind params.
    sql = _VECTOR_SEARCH_TEMPLATE.format(vector_type=vector_type)  # nosec B608
    return text(sql)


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

    def _resolve_model(self) -> tuple[int, int]:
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
        return model_id, db_dims

    def retrieve(self, query: str, *, top_k: int) -> tuple[RetrievedChunk, ...]:
        """Return top-k published chunks ordered by cosine similarity."""
        if top_k <= 0:
            raise ValueError("top_k must be a positive integer")
        if not query.strip():
            return ()

        model_id, dimensions = self._resolve_model()
        vectors = self._embedding_model.embed([query])
        if len(vectors) != 1:
            raise ValueError(f"Expected 1 query embedding vector, got {len(vectors)}")
        query_literal = format_pgvector(vectors[0])

        with self._engine.begin() as conn:
            conn.execute(
                _SET_HNSW_OPTIONS_SQL,
                {
                    "ef_search": str(HNSW_EF_SEARCH),
                    "iterative_scan": HNSW_ITERATIVE_SCAN,
                },
            )
            rows = conn.execute(
                vector_search_sql(dimensions),
                {
                    "model_id": model_id,
                    "query_embedding": query_literal,
                    "top_k": top_k,
                    "reference_heading": REFERENCE_HEADING_PATTERN,
                },
            ).all()

        return tuple(
            RetrievedChunk(
                source_id=str(row[1]),
                section_path=tuple(str(part) for part in (row[2] or ())),
                page_start=int(row[3]),
                page_end=int(row[4]),
                score=float(row[6]),
                chunk_id=int(row[0]),
                content=str(row[5]),
            )
            for row in rows
        )
