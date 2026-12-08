"""Application use case for selective chunk embedding generation (ADR 0010)."""

from collections.abc import Sequence
from dataclasses import dataclass

from easyoptics.domain.embeddings import (
    CorpusEmbeddingTargetRepository,
    EmbeddingModel,
    EmbeddingModelStatus,
    EmbeddingRepository,
    EmbeddingStepOutcome,
    GeneratedChunkEmbedding,
)

DEFAULT_EMBEDDING_BATCH_SIZE = 64


@dataclass(frozen=True, slots=True)
class EmbedCorpusCommandResult:
    """Presentation-safe summary returned by `EmbedExistingCorpusUseCase`."""

    model_id: int
    model_provider: str
    model_name: str
    model_version: str
    model_dimensions: int
    versions_processed: int
    total_generated: int
    total_reused: int
    activated: bool
    outcomes: tuple[EmbeddingStepOutcome, ...]


class EmbedDocumentVersionUseCase:
    """Generate or reuse embeddings for one `document_version` and model."""

    def __init__(
        self,
        *,
        model: EmbeddingModel,
        repository: EmbeddingRepository,
        batch_size: int = DEFAULT_EMBEDDING_BATCH_SIZE,
        initial_status: EmbeddingModelStatus = EmbeddingModelStatus.BUILDING,
    ) -> None:
        """Initialize the use case with an `EmbeddingModel` and repository."""
        if batch_size <= 0:
            raise ValueError("batch_size must be a positive integer")
        self._model = model
        self._repository = repository
        self._batch_size = batch_size
        self._initial_status = initial_status

    def execute(self, source_id: str, document_version_id: int) -> EmbeddingStepOutcome:
        """Reuse unchanged vectors and generate embeddings only for changed chunks."""
        info = self._model.model_info
        model_id = self._repository.ensure_model(info, status=self._initial_status)
        reused_count = self._repository.copy_reusable_embeddings(
            source_id, document_version_id, model_id
        )
        missing = self._repository.list_chunks_needing_embeddings(
            document_version_id, model_id
        )
        if not missing:
            return EmbeddingStepOutcome(
                source_id=source_id,
                document_version_id=document_version_id,
                model_id=model_id,
                generated_count=0,
                reused_count=reused_count,
            )

        to_save: list[GeneratedChunkEmbedding] = []
        for start in range(0, len(missing), self._batch_size):
            batch = missing[start : start + self._batch_size]
            vectors = self._model.embed([chunk.content for chunk in batch])
            if len(vectors) != len(batch):
                raise ValueError(
                    f"EmbeddingModel returned {len(vectors)} vectors "
                    f"for {len(batch)} texts"
                )
            for chunk, vector in zip(batch, vectors, strict=True):
                if len(vector) != info.dimensions:
                    raise ValueError(
                        f"Expected vector of dimension {info.dimensions}, "
                        f"got {len(vector)}"
                    )
                to_save.append(
                    GeneratedChunkEmbedding(
                        chunk_id=chunk.chunk_id,
                        content_hash=chunk.content_hash,
                        embedding=tuple(float(value) for value in vector),
                    )
                )

        generated_count = self._repository.save_chunk_embeddings(model_id, to_save)
        return EmbeddingStepOutcome(
            source_id=source_id,
            document_version_id=document_version_id,
            model_id=model_id,
            generated_count=generated_count,
            reused_count=reused_count,
        )


class EmbedExistingCorpusUseCase:
    """Generate/reuse embeddings across already-ingested document versions."""

    def __init__(
        self,
        *,
        model: EmbeddingModel,
        embedding_repository: EmbeddingRepository,
        target_repository: CorpusEmbeddingTargetRepository,
        batch_size: int = DEFAULT_EMBEDDING_BATCH_SIZE,
    ) -> None:
        """Initialize the use case with an `EmbeddingModel` and repositories."""
        self._model = model
        self._embedding_repository = embedding_repository
        self._target_repository = target_repository
        self._step = EmbedDocumentVersionUseCase(
            model=model,
            repository=embedding_repository,
            batch_size=batch_size,
            initial_status=EmbeddingModelStatus.BUILDING,
        )

    def execute(
        self,
        *,
        source_id: str | None = None,
        statuses: Sequence[str] | None = None,
        activate: bool = False,
    ) -> EmbedCorpusCommandResult:
        """Embed all matching versions idempotently and optionally activate model."""
        info = self._model.model_info
        model_id = self._embedding_repository.ensure_model(
            info, status=EmbeddingModelStatus.BUILDING
        )
        targets = self._target_repository.list_document_versions(
            source_id=source_id,
            statuses=statuses,
        )
        outcomes = tuple(
            self._step.execute(target.source_id, target.document_version_id)
            for target in targets
        )
        if activate:
            self._target_repository.activate_model(model_id)

        return EmbedCorpusCommandResult(
            model_id=model_id,
            model_provider=info.provider,
            model_name=info.name,
            model_version=info.version,
            model_dimensions=info.dimensions,
            versions_processed=len(outcomes),
            total_generated=sum(o.generated_count for o in outcomes),
            total_reused=sum(o.reused_count for o in outcomes),
            activated=activate,
            outcomes=outcomes,
        )
