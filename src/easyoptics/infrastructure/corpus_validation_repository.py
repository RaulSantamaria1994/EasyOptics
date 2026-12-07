"""PostgreSQL persistence adapter for automatic corpus validation (HU-002-07)."""

from collections import defaultdict

from sqlalchemy import Engine, text

from easyoptics.domain.validation import (
    StagingChunk,
    StagingDocumentBundle,
    StagingDocumentVersion,
)

_LIST_STAGING_VERSIONS_SQL = text(
    """
    SELECT
        dv.id,
        dv.source_id,
        s.kind AS source_kind,
        dv.sha256,
        dv.language,
        dv.market,
        dv.status
    FROM document_version dv
    JOIN source s ON s.id = dv.source_id
    WHERE dv.status = 'staging'
      AND (
          CAST(:source_id AS text) IS NULL
          OR dv.source_id = CAST(:source_id AS text)
      )
    ORDER BY dv.id
    """
)

_LIST_STAGING_CHUNKS_SQL = text(
    """
    SELECT
        c.id,
        c.document_version_id,
        c.stable_id,
        c.chunk_index,
        c.section_path,
        c.page_start,
        c.page_end,
        c.content,
        c.content_hash,
        c.status,
        (c.search_vector IS NOT NULL) AS has_search_vector
    FROM chunk c
    JOIN document_version dv ON dv.id = c.document_version_id
    WHERE dv.status = 'staging'
      AND (
          CAST(:source_id AS text) IS NULL
          OR dv.source_id = CAST(:source_id AS text)
      )
    ORDER BY c.document_version_id, c.chunk_index, c.id
    """
)

_PROMOTE_VERSION_SQL = text(
    """
    UPDATE document_version
    SET status = 'validated',
        validated_at = now()
    WHERE id = :document_version_id
      AND status = 'staging'
    RETURNING id
    """
)

_PROMOTE_CHUNKS_SQL = text(
    """
    UPDATE chunk
    SET status = 'validated'
    WHERE document_version_id = :document_version_id
      AND status = 'staging'
    """
)


class PostgresCorpusValidationRepository:
    """Repository backed by PostgreSQL using the `easyoptics_ingest` role."""

    def __init__(self, engine: Engine) -> None:
        """Initialize the repository with a SQLAlchemy engine."""
        self._engine = engine

    def list_staging_documents(
        self, source_id: str | None = None
    ) -> tuple[StagingDocumentBundle, ...]:
        """Return all `staging` document versions and their chunks."""
        params = {"source_id": source_id}
        with self._engine.connect() as conn:
            version_rows = (
                conn.execute(_LIST_STAGING_VERSIONS_SQL, params).mappings().all()
            )
            if not version_rows:
                return ()
            chunk_rows = conn.execute(_LIST_STAGING_CHUNKS_SQL, params).mappings().all()

        chunks_by_version: dict[int, list[StagingChunk]] = defaultdict(list)
        for row in chunk_rows:
            chunks_by_version[int(row["document_version_id"])].append(
                StagingChunk(
                    id=int(row["id"]),
                    stable_id=str(row["stable_id"]),
                    chunk_index=int(row["chunk_index"]),
                    section_path=tuple(str(part) for part in row["section_path"]),
                    page_start=int(row["page_start"]),
                    page_end=int(row["page_end"]),
                    content=str(row["content"]),
                    content_hash=str(row["content_hash"]),
                    status=str(row["status"]),
                    has_search_vector=bool(row["has_search_vector"]),
                )
            )

        bundles: list[StagingDocumentBundle] = []
        for row in version_rows:
            version_id = int(row["id"])
            version = StagingDocumentVersion(
                id=version_id,
                source_id=str(row["source_id"]),
                source_kind=str(row["source_kind"]),
                sha256=str(row["sha256"]),
                language=str(row["language"]),
                market=str(row["market"]) if row["market"] is not None else None,
                status=str(row["status"]),
            )
            bundles.append(
                StagingDocumentBundle(
                    version=version,
                    chunks=tuple(chunks_by_version.get(version_id, ())),
                )
            )
        return tuple(bundles)

    def promote_to_validated(self, document_version_id: int) -> bool:
        """Promote a `staging` document version and its chunks to `validated`."""
        params = {"document_version_id": document_version_id}
        with self._engine.begin() as conn:
            updated_id = conn.execute(_PROMOTE_VERSION_SQL, params).scalar_one_or_none()
            if updated_id is None:
                return False
            conn.execute(_PROMOTE_CHUNKS_SQL, params)
        return True
