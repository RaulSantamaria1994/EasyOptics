"""PostgreSQL adapter for source retirement and CMP-019 report (HU-002-08)."""

from sqlalchemy import Engine, text

from easyoptics.domain.retirement import (
    NonCommercialPublishedSource,
    SourceRetirementOutcome,
)

_LOCK_SOURCE_SQL = text(
    """
    SELECT id
    FROM source
    WHERE id = :source_id
    FOR UPDATE
    """
)

_COUNT_ALREADY_RETIRED_VERSIONS_SQL = text(
    """
    SELECT COUNT(*)
    FROM document_version
    WHERE source_id = :source_id
      AND status = 'retired'
    """
)

_RETIRE_VERSIONS_SQL = text(
    """
    UPDATE document_version
    SET status = 'retired',
        retired_at = now()
    WHERE source_id = :source_id
      AND status <> 'retired'
    """
)

_RETIRE_CHUNKS_SQL = text(
    """
    UPDATE chunk
    SET status = 'retired',
        retired_at = now()
    WHERE source_id = :source_id
      AND status <> 'retired'
    """
)

_LIST_NON_COMMERCIAL_PUBLISHED_SQL = text(
    """
    SELECT
        s.id AS source_id,
        s.title,
        s.license,
        s.permission_ref,
        COUNT(DISTINCT dv.id) AS published_versions,
        COUNT(c.id) AS published_chunks
    FROM source s
    JOIN document_version dv
      ON dv.source_id = s.id
     AND dv.status = 'published'
    LEFT JOIN chunk c
      ON c.document_version_id = dv.id
     AND c.status = 'published'
    WHERE s.non_commercial = true
    GROUP BY s.id, s.title, s.license, s.permission_ref
    ORDER BY s.id
    """
)


class PostgresCorpusRetirementRepository:
    """Repository backed by PostgreSQL using the `easyoptics_ingest` role."""

    def __init__(self, engine: Engine) -> None:
        """Initialize the repository with a SQLAlchemy engine."""
        self._engine = engine

    def retire_source(self, source_id: str) -> SourceRetirementOutcome:
        """Mark all non-retired versions and chunks of `source_id` as `retired`."""
        params = {"source_id": source_id}
        with self._engine.begin() as conn:
            exists = conn.execute(_LOCK_SOURCE_SQL, params).scalar_one_or_none()
            if exists is None:
                return SourceRetirementOutcome(
                    source_id=source_id,
                    found=False,
                    versions_retired=0,
                    chunks_retired=0,
                    already_retired_versions=0,
                )

            already_retired = int(
                conn.execute(_COUNT_ALREADY_RETIRED_VERSIONS_SQL, params).scalar_one()
            )
            versions_result = conn.execute(_RETIRE_VERSIONS_SQL, params)
            chunks_result = conn.execute(_RETIRE_CHUNKS_SQL, params)

        return SourceRetirementOutcome(
            source_id=source_id,
            found=True,
            versions_retired=int(versions_result.rowcount or 0),
            chunks_retired=int(chunks_result.rowcount or 0),
            already_retired_versions=already_retired,
        )

    def list_non_commercial_published(
        self,
    ) -> tuple[NonCommercialPublishedSource, ...]:
        """List `non_commercial=True` sources that have published content."""
        with self._engine.connect() as conn:
            rows = conn.execute(_LIST_NON_COMMERCIAL_PUBLISHED_SQL).mappings().all()

        return tuple(
            NonCommercialPublishedSource(
                source_id=str(row["source_id"]),
                title=str(row["title"]),
                license=str(row["license"]),
                permission_ref=(
                    str(row["permission_ref"])
                    if row["permission_ref"] is not None
                    else None
                ),
                published_versions=int(row["published_versions"]),
                published_chunks=int(row["published_chunks"]),
            )
            for row in rows
        )
