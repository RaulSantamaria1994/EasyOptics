"""Domain types and ports for incremental corpus ingestion (HU-002-05, ADR 0009)."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Protocol

from easyoptics.domain.admission import DirectoryAdmissionReport, RejectedSource
from easyoptics.domain.chunking import TextChunk
from easyoptics.domain.manifest import ManifestSource, SourceManifest


class IngestionStatus(StrEnum):
    """Outcome for a single admitted document source."""

    INGESTED = "ingested"
    SKIPPED = "skipped"


@dataclass(frozen=True, slots=True)
class SourceIngestionOutcome:
    """Result of ingesting or skipping one admitted source."""

    source_id: str
    sha256: str
    status: IngestionStatus
    document_version_id: int
    chunk_count: int
    warnings: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class IngestionReport:
    """Aggregated outcome of an incremental ingestion run."""

    outcomes: tuple[SourceIngestionOutcome, ...]
    rejected: tuple[RejectedSource, ...]
    skipped_catalogs: tuple[str, ...] = ()

    @property
    def ingested_count(self) -> int:
        """Number of sources newly persisted in `staging`."""
        return sum(
            1 for item in self.outcomes if item.status is IngestionStatus.INGESTED
        )

    @property
    def skipped_count(self) -> int:
        """Number of unchanged sources skipped by hash."""
        return sum(
            1 for item in self.outcomes if item.status is IngestionStatus.SKIPPED
        )

    @property
    def rejected_count(self) -> int:
        """Number of candidate files rejected during admission checks."""
        return len(self.rejected)

    @property
    def has_rejections(self) -> bool:
        """Return True when at least one candidate file failed admission."""
        return bool(self.rejected)


class ManifestLoader(Protocol):
    """Port for loading and validating a `SourceManifest` from disk."""

    def __call__(self, path: Path) -> SourceManifest:
        """Load and validate the manifest at `path`."""
        ...


class DirectoryAdmissionChecker(Protocol):
    """Port for checking candidate files in `data_dir` against a manifest."""

    def __call__(
        self, data_dir: Path, manifest: SourceManifest
    ) -> DirectoryAdmissionReport:
        """Validate candidate files in `data_dir`."""
        ...


class CorpusRepository(Protocol):
    """Persistence port for incremental document ingestion (`easyoptics_ingest`)."""

    def find_document_version_id(
        self, source_id: str, sha256: str, content_sha256: str
    ) -> int | None:
        """Return the `document_version.id` with this PDF and this text, if any.

        The same PDF can have several versions when its extracted text changes
        (#206); `content_sha256` is `easyoptics.domain.chunking.content_sha256`.
        """
        ...

    def ingest_document_version(
        self,
        source: ManifestSource,
        sha256: str,
        chunks: Sequence[TextChunk],
    ) -> int:
        """Persist `source`, a new `staging` `document_version`, and its chunks.

        The version records `content_sha256(chunks)`.
        """
        ...


@dataclass(frozen=True, slots=True)
class StoredChunkPages:
    """Identity, content hash and pages of a chunk already in the corpus (#204)."""

    stable_id: str
    content_hash: str
    page_start: int
    page_end: int


class ChunkPagesRepository(Protocol):
    """Port to correct the pages of chunks already loaded (`easyoptics_ingest`)."""

    def find_current_version_id(self, source_id: str, sha256: str) -> int | None:
        """Return the newest version of this PDF that is not retired, if any.

        A PDF can have several versions when its extracted text changes (#206).
        """
        ...

    def stored_chunk_pages(self, version_id: int) -> Sequence[StoredChunkPages]:
        """Return the chunks of one document version."""
        ...

    def update_chunk_pages(
        self, version_id: int, pages: Mapping[str, tuple[int, int]]
    ) -> None:
        """Set `(page_start, page_end)` by `stable_id`, in one transaction."""
        ...
