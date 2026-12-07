"""PostgreSQL persistence adapter for corpus ingestion (ADR 0009, SEC-004)."""

from collections.abc import Sequence

from sqlalchemy import Engine, text

from easyoptics.domain.chunking import TextChunk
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
    WHERE source_id = :source_id AND sha256 = :sha256
    """
)

_INSERT_VERSION_SQL = text(
    """
    INSERT INTO document_version (source_id, sha256, language, market, status)
    VALUES (:source_id, :sha256, :language, :market, 'staging')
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


def ts_config_for_language(language: str) -> str:
    """Map an ISO 639-1 language code to a PostgreSQL text search config."""
    return _LANGUAGE_TS_CONFIG.get(language.strip().lower(), "simple")


class PostgresCorpusRepository:
    """Repository backed by PostgreSQL using the `easyoptics_ingest` role."""

    def __init__(self, engine: Engine) -> None:
        """Initialize the repository with a SQLAlchemy engine."""
        self._engine = engine

    def find_document_version_id(self, source_id: str, sha256: str) -> int | None:
        """Return the existing `document_version.id` for `(source_id, sha256)`."""
        with self._engine.connect() as conn:
            found = conn.execute(
                _FIND_VERSION_SQL,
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
