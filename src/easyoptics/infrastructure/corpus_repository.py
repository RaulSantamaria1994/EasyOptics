"""PostgreSQL persistence adapter for corpus ingestion (ADR 0009, SEC-004)."""

from collections.abc import Mapping, Sequence

from sqlalchemy import Engine, text

from easyoptics.domain.chunking import TextChunk, content_sha256
from easyoptics.domain.ingestion import StoredChunkPages
from easyoptics.domain.manifest import ManifestSource

_LANGUAGE_TS_CONFIG: dict[str, str] = {
    "en": "english",
    "es": "spanish",
    "fr": "french",
    "de": "german",
    "it": "italian",
    "pt": "portuguese",
}

_UPSERT_SOURCE_SQL = text(
    """
    INSERT INTO source (
        id, kind, title, holder, url, doi, license, license_url,
        license_checked_at, tdm_reservation, tdm_checked_at, permission_ref,
        non_commercial, language, market, valid_from, sha256, downloaded_at
    ) VALUES (
        :id, :kind, :title, :holder, :url, :doi, :license, :license_url,
        :license_checked_at, :tdm_reservation, :tdm_checked_at, :permission_ref,
        :non_commercial, :language, :market, :valid_from, :sha256, :downloaded_at
    )
    ON CONFLICT (id) DO UPDATE SET
        kind = EXCLUDED.kind,
        title = EXCLUDED.title,
        holder = EXCLUDED.holder,
        url = EXCLUDED.url,
        doi = EXCLUDED.doi,
        license = EXCLUDED.license,
        license_url = EXCLUDED.license_url,
        license_checked_at = EXCLUDED.license_checked_at,
        tdm_reservation = EXCLUDED.tdm_reservation,
        tdm_checked_at = EXCLUDED.tdm_checked_at,
        permission_ref = EXCLUDED.permission_ref,
        non_commercial = EXCLUDED.non_commercial,
        language = EXCLUDED.language,
        market = EXCLUDED.market,
        valid_from = EXCLUDED.valid_from,
        sha256 = EXCLUDED.sha256,
        downloaded_at = EXCLUDED.downloaded_at,
        updated_at = now()
    """
)

_FIND_VERSION_SQL = text(
    """
    SELECT id
    FROM document_version
    WHERE source_id = :source_id
      AND sha256 = :sha256
      AND content_sha256 = :content_sha256
    """
)

_FIND_CURRENT_VERSION_SQL = text(
    """
    SELECT id
    FROM document_version
    WHERE source_id = :source_id AND sha256 = :sha256 AND status <> 'retired'
    ORDER BY id DESC
    LIMIT 1
    """
)

_INSERT_VERSION_SQL = text(
    """
    INSERT INTO document_version (
        source_id, sha256, content_sha256, language, market, status
    )
    VALUES (:source_id, :sha256, :content_sha256, :language, :market, 'staging')
    RETURNING id
    """
)

_INSERT_CHUNK_SQL = text(
    """
    INSERT INTO chunk (
        document_version_id, source_id, market, status, stable_id, chunk_index,
        section_path, page_start, page_end, content, content_hash, search_vector
    ) VALUES (
        :document_version_id, :source_id, :market, 'staging', :stable_id, :chunk_index,
        :section_path, :page_start, :page_end, :content, :content_hash,
        to_tsvector(CAST(:ts_config AS regconfig), :content)
    )
    """
)


_STORED_PAGES_SQL = text(
    """
    SELECT stable_id, content_hash, page_start, page_end
    FROM chunk
    WHERE document_version_id = :version_id
    ORDER BY chunk_index
    """
)

_UPDATE_PAGES_SQL = text(
    """
    UPDATE chunk
    SET page_start = :page_start, page_end = :page_end
    WHERE document_version_id = :version_id AND stable_id = :stable_id
    """
)


def ts_config_for_language(language: str) -> str:
    """Map an ISO 639-1 language code to a PostgreSQL text search config."""
    return _LANGUAGE_TS_CONFIG.get(language.strip().lower(), "simple")


class PostgresCorpusRepository:
    """Repository backed by PostgreSQL using the `easyoptics_ingest` role."""

    def __init__(self, engine: Engine) -> None:
        """Initialize the repository with a SQLAlchemy engine."""
        self._engine = engine

    def find_document_version_id(
        self, source_id: str, sha256: str, content_sha256: str
    ) -> int | None:
        """Return the `document_version.id` with this PDF and this text, if any."""
        with self._engine.connect() as conn:
            found = conn.execute(
                _FIND_VERSION_SQL,
                {
                    "source_id": source_id,
                    "sha256": sha256,
                    "content_sha256": content_sha256,
                },
            ).scalar_one_or_none()
        return int(found) if found is not None else None

    def find_current_version_id(self, source_id: str, sha256: str) -> int | None:
        """Return the newest version of this PDF that is not retired, if any."""
        with self._engine.connect() as conn:
            found = conn.execute(
                _FIND_CURRENT_VERSION_SQL,
                {"source_id": source_id, "sha256": sha256},
            ).scalar_one_or_none()
        return int(found) if found is not None else None

    def ingest_document_version(
        self,
        source: ManifestSource,
        sha256: str,
        chunks: Sequence[TextChunk],
    ) -> int:
        """Persist `source`, a new `staging` `document_version`, and its chunks."""
        ts_config = ts_config_for_language(source.language)
        with self._engine.begin() as conn:
            conn.execute(
                _UPSERT_SOURCE_SQL,
                {
                    "id": source.id,
                    "kind": source.kind.value,
                    "title": source.title,
                    "holder": source.holder,
                    "url": source.url,
                    "doi": source.doi,
                    "license": source.license,
                    "license_url": source.license_url,
                    "license_checked_at": source.license_checked_at,
                    "tdm_reservation": source.tdm_reservation.value,
                    "tdm_checked_at": source.tdm_checked_at,
                    "permission_ref": source.permission_ref,
                    "non_commercial": source.non_commercial,
                    "language": source.language,
                    "market": source.market,
                    "valid_from": source.valid_from,
                    "sha256": source.sha256,
                    "downloaded_at": source.downloaded_at,
                },
            )
            version_id = conn.execute(
                _INSERT_VERSION_SQL,
                {
                    "source_id": source.id,
                    "sha256": sha256,
                    "content_sha256": content_sha256(chunks),
                    "language": source.language,
                    "market": source.market,
                },
            ).scalar_one()

            if chunks:
                conn.execute(
                    _INSERT_CHUNK_SQL,
                    [
                        {
                            "document_version_id": version_id,
                            "source_id": source.id,
                            "market": source.market,
                            "stable_id": chunk.stable_id,
                            "chunk_index": chunk.chunk_index,
                            "section_path": list(chunk.section_path),
                            "page_start": chunk.page_start,
                            "page_end": chunk.page_end,
                            "content": chunk.content,
                            "content_hash": chunk.content_hash,
                            "ts_config": ts_config,
                        }
                        for chunk in chunks
                    ],
                )

        return int(version_id)

    def stored_chunk_pages(self, version_id: int) -> Sequence[StoredChunkPages]:
        """Return the chunks of one document version (#204)."""
        with self._engine.connect() as conn:
            rows = conn.execute(_STORED_PAGES_SQL, {"version_id": version_id}).all()
        return [
            StoredChunkPages(
                stable_id=str(row.stable_id),
                content_hash=str(row.content_hash),
                page_start=int(row.page_start),
                page_end=int(row.page_end),
            )
            for row in rows
        ]

    def update_chunk_pages(
        self, version_id: int, pages: Mapping[str, tuple[int, int]]
    ) -> None:
        """Set `(page_start, page_end)` by `stable_id`, in one transaction (#204)."""
        if not pages:
            return
        with self._engine.begin() as conn:
            conn.execute(
                _UPDATE_PAGES_SQL,
                [
                    {
                        "version_id": version_id,
                        "stable_id": stable_id,
                        "page_start": start,
                        "page_end": end,
                    }
                    for stable_id, (start, end) in pages.items()
                ],
            )
