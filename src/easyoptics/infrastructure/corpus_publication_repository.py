"""PostgreSQL persistence adapter for review and publication (HU-002-07, SEC-004)."""

from sqlalchemy import Engine, TextClause, text

from easyoptics.domain.publication import (
    TransitionFailureReason,
    TransitionOutcome,
    ValidatedVersionSummary,
)
from easyoptics.domain.validation import ReviewStatus

_LIST_VALIDATED_SQL = text(
    """
    SELECT
        dv.id AS document_version_id,
        dv.source_id,
        s.kind AS source_kind,
        s.title,
        dv.language,
        dv.market,
        dv.sha256,
        dv.validated_at,
        COUNT(c.id) AS chunk_count
    FROM document_version dv
    JOIN source s ON s.id = dv.source_id
    LEFT JOIN chunk c ON c.document_version_id = dv.id
    WHERE dv.status = 'validated'
      AND (
          CAST(:source_id AS text) IS NULL
          OR dv.source_id = CAST(:source_id AS text)
      )
    GROUP BY
        dv.id,
        dv.source_id,
        s.kind,
        s.title,
        dv.language,
        dv.market,
        dv.sha256,
        dv.validated_at
    ORDER BY dv.id
    """
)

_RESOLVE_VERSION_IDS_SQL = text(
    """
    SELECT id
    FROM document_version
    WHERE source_id = :source_id
      AND status = :expected_status
    ORDER BY id
    """
)

_LOCK_VERSION_SQL = text(
    """
    SELECT id, source_id, status
    FROM document_version
    WHERE id = :version_id
    FOR UPDATE
    """
)

_COUNT_CHUNKS_SQL = text(
    """
    SELECT
        COUNT(*) AS total,
        COUNT(*) FILTER (WHERE status = :expected_status) AS matching
    FROM chunk
    WHERE document_version_id = :version_id
    """
)

_PROMOTE_TO_REVIEWED_SQL = text(
    """
    UPDATE document_version
    SET status = 'reviewed',
        reviewed_at = now()
    WHERE id = :version_id
      AND status = 'validated'
    """
)

_PROMOTE_TO_PUBLISHED_SQL = text(
    """
    UPDATE document_version
    SET status = 'published',
        published_at = now()
    WHERE id = :version_id
      AND status = 'reviewed'
    """
)

_UPDATE_CHUNKS_STATUS_SQL = text(
    """
    UPDATE chunk
    SET status = :new_status
    WHERE document_version_id = :version_id
    """
)

_RETIRE_PREVIOUS_VERSIONS_SQL = text(
    """
    UPDATE document_version
    SET status = 'retired',
        retired_at = now()
    WHERE source_id = :source_id
      AND id <> :version_id
      AND status = 'published'
    RETURNING id
    """
)

_RETIRE_CHUNKS_FOR_VERSIONS_SQL = text(
    """
    UPDATE chunk
    SET status = 'retired',
        retired_at = now()
    WHERE document_version_id = ANY(:version_ids)
      AND status <> 'retired'
    """
)


class PostgresCorpusPublicationRepository:
    """Repository backed by PostgreSQL using the `easyoptics_ingest` role."""

    def __init__(self, engine: Engine) -> None:
        """Initialize the repository with a SQLAlchemy engine."""
        self._engine = engine

    def list_validated(
        self, source_id: str | None = None
    ) -> tuple[ValidatedVersionSummary, ...]:
        """Return all `validated` document versions awaiting expert review."""
        with self._engine.connect() as conn:
            rows = (
                conn.execute(_LIST_VALIDATED_SQL, {"source_id": source_id})
                .mappings()
                .all()
            )
        return tuple(
            ValidatedVersionSummary(
                document_version_id=int(row["document_version_id"]),
                source_id=str(row["source_id"]),
                source_kind=str(row["source_kind"]),
                title=str(row["title"]),
                language=str(row["language"]),
                market=str(row["market"]) if row["market"] is not None else None,
                sha256=str(row["sha256"]),
                chunk_count=int(row["chunk_count"]),
                validated_at=row["validated_at"],
            )
            for row in rows
        )

    def resolve_version_ids(
        self, source_id: str, expected_status: ReviewStatus
    ) -> tuple[int, ...]:
        """Return version IDs for `source_id` matching `expected_status`."""
        with self._engine.connect() as conn:
            ids = conn.execute(
                _RESOLVE_VERSION_IDS_SQL,
                {"source_id": source_id, "expected_status": expected_status.value},
            ).scalars()
            return tuple(int(vid) for vid in ids)

    def mark_reviewed(self, document_version_id: int) -> TransitionOutcome:
        """Transition a `validated` document version and its chunks to `reviewed`."""
        return self._transition_version(
            document_version_id=document_version_id,
            expected_status=ReviewStatus.VALIDATED,
            target_status=ReviewStatus.REVIEWED,
            promote_sql=_PROMOTE_TO_REVIEWED_SQL,
            retire_previous=False,
        )

    def publish_version(
        self, document_version_id: int, *, retire_previous: bool = True
    ) -> TransitionOutcome:
        """Transition a `reviewed` document version to `published`."""
        return self._transition_version(
            document_version_id=document_version_id,
            expected_status=ReviewStatus.REVIEWED,
            target_status=ReviewStatus.PUBLISHED,
            promote_sql=_PROMOTE_TO_PUBLISHED_SQL,
            retire_previous=retire_previous,
        )

    def _transition_version(
        self,
        *,
        document_version_id: int,
        expected_status: ReviewStatus,
        target_status: ReviewStatus,
        promote_sql: TextClause,
        retire_previous: bool,
    ) -> TransitionOutcome:
        with self._engine.begin() as conn:
            row = (
                conn.execute(_LOCK_VERSION_SQL, {"version_id": document_version_id})
                .mappings()
                .one_or_none()
            )
            if row is None:
                return TransitionOutcome(
                    document_version_id=document_version_id,
                    source_id=None,
                    previous_status=None,
                    new_status=target_status.value,
                    chunks_updated=0,
                    failure_reason=TransitionFailureReason.NOT_FOUND,
                    message=f"document_version {document_version_id} was not found",
                )

            source_id = str(row["source_id"])
            current_status = str(row["status"])
            if current_status != expected_status.value:
                return TransitionOutcome(
                    document_version_id=document_version_id,
                    source_id=source_id,
                    previous_status=current_status,
                    new_status=current_status,
                    chunks_updated=0,
                    failure_reason=TransitionFailureReason.INVALID_STATUS,
                    message=(
                        f"expected status '{expected_status.value}', "
                        f"got '{current_status}'"
                    ),
                )

            counts = (
                conn.execute(
                    _COUNT_CHUNKS_SQL,
                    {
                        "version_id": document_version_id,
                        "expected_status": expected_status.value,
                    },
                )
                .mappings()
                .one()
            )
            total_chunks = int(counts["total"])
            matching_chunks = int(counts["matching"])
            if total_chunks == 0:
                return TransitionOutcome(
                    document_version_id=document_version_id,
                    source_id=source_id,
                    previous_status=current_status,
                    new_status=current_status,
                    chunks_updated=0,
                    failure_reason=TransitionFailureReason.NO_CHUNKS,
                    message="document_version has no chunks",
                )
            if matching_chunks != total_chunks:
                return TransitionOutcome(
                    document_version_id=document_version_id,
                    source_id=source_id,
                    previous_status=current_status,
                    new_status=current_status,
                    chunks_updated=0,
                    failure_reason=TransitionFailureReason.INCONSISTENT_CHUNKS,
                    message=(
                        f"only {matching_chunks}/{total_chunks} chunks are in "
                        f"'{expected_status.value}'"
                    ),
                )

            conn.execute(promote_sql, {"version_id": document_version_id})
            chunk_result = conn.execute(
                _UPDATE_CHUNKS_STATUS_SQL,
                {
                    "version_id": document_version_id,
                    "new_status": target_status.value,
                },
            )

            retired_ids: tuple[int, ...] = ()
            if target_status is ReviewStatus.PUBLISHED and retire_previous:
                retired_rows = conn.execute(
                    _RETIRE_PREVIOUS_VERSIONS_SQL,
                    {"source_id": source_id, "version_id": document_version_id},
                ).scalars()
                retired_ids = tuple(int(vid) for vid in retired_rows)
                if retired_ids:
                    conn.execute(
                        _RETIRE_CHUNKS_FOR_VERSIONS_SQL,
                        {"version_ids": list(retired_ids)},
                    )

            return TransitionOutcome(
                document_version_id=document_version_id,
                source_id=source_id,
                previous_status=current_status,
                new_status=target_status.value,
                chunks_updated=int(chunk_result.rowcount or total_chunks),
                retired_previous_version_ids=retired_ids,
            )
