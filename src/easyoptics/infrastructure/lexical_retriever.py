"""Lexical full-text retriever over `chunk.search_vector` (#174, SEC-004)."""

from sqlalchemy import Engine, text

from easyoptics.domain.evaluation import RetrievedChunk

# Text search configurations a question may be normalised with (decision 2 of
# #174). `spanish` is the default until #178 measures hybrid retrieval.
QUESTION_TS_CONFIGS = frozenset({"english", "spanish", "simple"})
DEFAULT_QUESTION_TS_CONFIG = "spanish"

# The question is normalised with the chosen configuration and its lexemes are
# joined with OR (decision 1). The joined query is parsed with `simple` so the
# lexemes are not stemmed twice; quotes and backslashes are escaped so each
# lexeme stays one quoted tsquery operand. A question with no lexemes yields a
# NULL tsquery and so no rows. Ranking is `ts_rank_cd` (decision 3), with `c.id`
# as a deterministic tie-break.
_LEXICAL_SEARCH_SQL = text(
    r"""
    WITH q AS (
        SELECT to_tsquery(
                   'simple',
                   string_agg(
                       '''' || replace(replace(lexeme, '\', '\\'), '''', '''''')
                       || '''',
                       ' | '
                   )
               ) AS tsq
        FROM unnest(
            tsvector_to_array(to_tsvector(CAST(:ts_config AS regconfig), :query))
        ) AS lexeme
    )
    SELECT c.id,
           c.source_id,
           c.section_path,
           c.page_start,
           c.page_end,
           c.content,
           ts_rank_cd(c.search_vector, q.tsq) AS score
    FROM q
    JOIN chunk c ON c.search_vector @@ q.tsq
    JOIN document_version dv ON dv.id = c.document_version_id
    WHERE c.status = 'published'
      AND dv.status = 'published'
      AND c.retired_at IS NULL
      AND dv.retired_at IS NULL
    ORDER BY score DESC, c.id ASC
    LIMIT :top_k
    """
)


class PostgresLexicalRetriever:
    """`ChunkRetriever` ranking published chunks by full-text match."""

    def __init__(
        self, engine: Engine, *, ts_config: str = DEFAULT_QUESTION_TS_CONFIG
    ) -> None:
        """Initialize with a read-only engine and a question text configuration."""
        if ts_config not in QUESTION_TS_CONFIGS:
            raise ValueError(
                f"ts_config must be one of {sorted(QUESTION_TS_CONFIGS)}, "
                f"got {ts_config!r}"
            )
        self._engine = engine
        self._ts_config = ts_config

    def retrieve(self, query: str, *, top_k: int) -> tuple[RetrievedChunk, ...]:
        """Return top-k published chunks ordered by full-text relevance."""
        if top_k <= 0:
            raise ValueError("top_k must be a positive integer")
        if not query.strip():
            return ()
        with self._engine.connect() as conn:
            rows = conn.execute(
                _LEXICAL_SEARCH_SQL,
                {"ts_config": self._ts_config, "query": query, "top_k": top_k},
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
