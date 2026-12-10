"""Correct the pages of chunks already in the corpus (#204).

Re-extracts and re-chunks each loaded version. The pages are updated only if
every chunk keeps its `stable_id` and `content_hash`: the text, its review and
its embeddings stay valid because the text does not change.
"""

from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path

from easyoptics.domain.chunking import DocumentChunker
from easyoptics.domain.documents import PdfLoader
from easyoptics.domain.ingestion import (
    ChunkPagesRepository,
    DirectoryAdmissionChecker,
    ManifestLoader,
)
from easyoptics.domain.manifest import SourceKind


class RepageStatus(StrEnum):
    """Outcome for one source."""

    UPDATED = "updated"
    UNCHANGED = "unchanged"
    MISMATCH = "mismatch"
    NOT_INGESTED = "not_ingested"


@dataclass(frozen=True, slots=True)
class RepageOutcome:
    """Result for one source and its loaded version."""

    source_id: str
    status: RepageStatus
    document_version_id: int | None = None
    chunk_count: int = 0
    changed_count: int = 0
    detail: str = ""


@dataclass(frozen=True, slots=True)
class RepageCommandResult:
    """Summary returned by `RepageCorpusUseCase`."""

    outcomes: tuple[RepageOutcome, ...]

    @property
    def has_mismatches(self) -> bool:
        """Return True if any version was left untouched for a text mismatch."""
        return self.mismatch_count > 0

    @property
    def mismatch_count(self) -> int:
        """Versions left untouched for a text mismatch."""
        return sum(1 for item in self.outcomes if item.status is RepageStatus.MISMATCH)

    @property
    def changed_count(self) -> int:
        """Total chunks whose pages changed."""
        return sum(item.changed_count for item in self.outcomes)


class RepageCorpusUseCase:
    """Recompute chunk pages for the versions whose files are in `data_dir`."""

    def __init__(
        self,
        *,
        manifest_loader: ManifestLoader,
        admission_checker: DirectoryAdmissionChecker,
        pdf_loader: PdfLoader,
        chunker: DocumentChunker,
        repository: ChunkPagesRepository,
    ) -> None:
        """Inject the ports shared with ingestion."""
        self._manifest_loader = manifest_loader
        self._admission_checker = admission_checker
        self._pdf_loader = pdf_loader
        self._chunker = chunker
        self._repository = repository

    def execute(self, *, data_dir: Path, manifest_path: Path) -> RepageCommandResult:
        """Correct pages version by version; a mismatch leaves its version as is."""
        manifest = self._manifest_loader(manifest_path)
        admission = self._admission_checker(data_dir, manifest)
        outcomes: list[RepageOutcome] = []
        for item in admission.admitted:
            if item.source.kind is SourceKind.CATALOG:
                continue
            version_id = self._repository.find_document_version_id(
                item.source.id, item.sha256
            )
            if version_id is None:
                outcomes.append(
                    RepageOutcome(item.source.id, RepageStatus.NOT_INGESTED)
                )
                continue
            outcomes.append(self._repage(item.source.id, item.file_path, version_id))
        return RepageCommandResult(outcomes=tuple(outcomes))

    def _repage(self, source_id: str, path: Path, version_id: int) -> RepageOutcome:
        stored = {
            chunk.stable_id: chunk
            for chunk in self._repository.stored_chunk_pages(version_id)
        }
        fresh = self._chunker.chunk(source_id, self._pdf_loader.load(path))
        fresh_ids = [chunk.stable_id for chunk in fresh]
        if sorted(fresh_ids) != sorted(stored):
            return RepageOutcome(
                source_id,
                RepageStatus.MISMATCH,
                version_id,
                len(stored),
                detail=f"chunk ids differ ({len(fresh)} new, {len(stored)} stored)",
            )
        changed: dict[str, tuple[int, int]] = {}
        for chunk in fresh:
            old = stored[chunk.stable_id]
            if chunk.content_hash != old.content_hash:
                return RepageOutcome(
                    source_id,
                    RepageStatus.MISMATCH,
                    version_id,
                    len(stored),
                    detail=f"content differs for {chunk.stable_id}",
                )
            if (chunk.page_start, chunk.page_end) != (old.page_start, old.page_end):
                changed[chunk.stable_id] = (chunk.page_start, chunk.page_end)
        if not changed:
            return RepageOutcome(
                source_id, RepageStatus.UNCHANGED, version_id, len(stored)
            )
        self._repository.update_chunk_pages(version_id, changed)
        return RepageOutcome(
            source_id, RepageStatus.UPDATED, version_id, len(stored), len(changed)
        )
