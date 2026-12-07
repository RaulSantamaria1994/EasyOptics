"""Application use case for selective chunk embedding generation (ADR 0010)."""

from easyoptics.domain.embeddings import (
    EmbeddingModel,
    EmbeddingModelStatus,
    EmbeddingRepository,
    EmbeddingStepOutcome,
    GeneratedChunkEmbedding,
)

DEFAULT_EMBEDDING_BATCH_SIZE = 64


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
