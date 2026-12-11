"""Application use case for incremental, idempotent corpus ingestion."""

from dataclasses import dataclass
from pathlib import Path

from easyoptics.application.embeddings import EmbedDocumentVersionUseCase
from easyoptics.domain.chunking import DocumentChunker, content_sha256
from easyoptics.domain.documents import PdfLoader
from easyoptics.domain.ingestion import (
    CorpusRepository,
    DirectoryAdmissionChecker,
    IngestionStatus,
    ManifestLoader,
    SourceIngestionOutcome,
)
from easyoptics.domain.manifest import SourceKind


@dataclass(frozen=True, slots=True)
class CliOutcomeView:
    """Presentation-safe view of a processed source."""

    source_id: str
    status: str
    document_version_id: int
    chunk_count: int
    warnings: tuple[str, ...]
    embeddings_generated: int = 0
    embeddings_reused: int = 0


@dataclass(frozen=True, slots=True)
class CliRejectionView:
    """Presentation-safe view of a rejected candidate file."""

    source_id: str
    file_path: str
    reason: str
    message: str


@dataclass(frozen=True, slots=True)
class IngestCommandResult:
    """Presentation-safe summary returned by `IngestCorpusUseCase`."""

    outcomes: tuple[CliOutcomeView, ...]
    rejected: tuple[CliRejectionView, ...]
    skipped_catalogs: tuple[str, ...]

    @property
    def ingested_count(self) -> int:
        """Count of newly ingested document versions."""
        return sum(
            1 for item in self.outcomes if item.status == IngestionStatus.INGESTED.value
        )

    @property
    def skipped_count(self) -> int:
        """Count of sources skipped because their PDF and text are already loaded."""
        return sum(
            1 for item in self.outcomes if item.status == IngestionStatus.SKIPPED.value
        )

    @property
    def has_rejections(self) -> bool:
        """Return True if any candidate file failed admission checks."""
        return bool(self.rejected)


class IngestCorpusUseCase:
    """Orchestrate manifest validation, admission, extraction, chunking, and load."""

    def __init__(
        self,
        *,
        manifest_loader: ManifestLoader,
        admission_checker: DirectoryAdmissionChecker,
        pdf_loader: PdfLoader,
        chunker: DocumentChunker,
        repository: CorpusRepository,
        embedding_step: EmbedDocumentVersionUseCase | None = None,
    ) -> None:
        """Inject all ports required for corpus ingestion."""
        self._manifest_loader = manifest_loader
        self._admission_checker = admission_checker
        self._pdf_loader = pdf_loader
        self._chunker = chunker
        self._repository = repository
        self._embedding_step = embedding_step

    def execute(self, *, data_dir: Path, manifest_path: Path) -> IngestCommandResult:
        """Run incremental ingestion over `data_dir` against `manifest_path`."""
        manifest = self._manifest_loader(manifest_path)
        admission = self._admission_checker(data_dir, manifest)

        outcomes: list[CliOutcomeView] = []
        skipped_catalogs: list[str] = []

        for item in admission.admitted:
            if item.source.kind is SourceKind.CATALOG:
                skipped_catalogs.append(item.source.id)
                continue

            extracted = self._pdf_loader.load(item.file_path)
            chunks = self._chunker.chunk(item.source.id, extracted)
            existing_version_id = self._repository.find_document_version_id(
                item.source.id, item.sha256, content_sha256(chunks)
            )
            if existing_version_id is not None:
                generated = 0
                reused = 0
                if self._embedding_step is not None:
                    emb_outcome = self._embedding_step.execute(
                        item.source.id, existing_version_id
                    )
                    generated = emb_outcome.generated_count
                    reused = emb_outcome.reused_count
                outcome = SourceIngestionOutcome(
                    source_id=item.source.id,
                    sha256=item.sha256,
                    status=IngestionStatus.SKIPPED,
                    document_version_id=existing_version_id,
                    chunk_count=0,
                )
                outcomes.append(
                    CliOutcomeView(
                        source_id=outcome.source_id,
                        status=outcome.status.value,
                        document_version_id=outcome.document_version_id,
                        chunk_count=outcome.chunk_count,
                        warnings=outcome.warnings,
                        embeddings_generated=generated,
                        embeddings_reused=reused,
                    )
                )
                continue

            version_id = self._repository.ingest_document_version(
                item.source, item.sha256, chunks
            )
            generated = 0
            reused = 0
            if self._embedding_step is not None:
                emb_outcome = self._embedding_step.execute(item.source.id, version_id)
                generated = emb_outcome.generated_count
                reused = emb_outcome.reused_count
            outcome = SourceIngestionOutcome(
                source_id=item.source.id,
                sha256=item.sha256,
                status=IngestionStatus.INGESTED,
                document_version_id=version_id,
                chunk_count=len(chunks),
                warnings=extracted.warnings,
            )
            outcomes.append(
                CliOutcomeView(
                    source_id=outcome.source_id,
                    status=outcome.status.value,
                    document_version_id=outcome.document_version_id,
                    chunk_count=outcome.chunk_count,
                    warnings=outcome.warnings,
                    embeddings_generated=generated,
                    embeddings_reused=reused,
                )
            )

        rejected = tuple(
            CliRejectionView(
                source_id=rej.source_id,
                file_path=str(rej.file_path),
                reason=rej.reason.value,
                message=rej.message,
            )
            for rej in admission.rejected
        )

        return IngestCommandResult(
            outcomes=tuple(outcomes),
            rejected=rejected,
            skipped_catalogs=tuple(skipped_catalogs),
        )
