"""Domain entities and ports for versioned text embeddings (ADR 0010, SEC-009)."""

from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum
from typing import Protocol


class EmbeddingModelStatus(StrEnum):
    """Lifecycle states of a registered embedding model."""

    BUILDING = "building"
    ACTIVE = "active"
    RETIRED = "retired"


@dataclass(frozen=True, slots=True)
class EmbeddingModelInfo:
    """Identity and vector dimensionality of an embedding model."""

    provider: str
    name: str
    version: str
    dimensions: int

    def __post_init__(self) -> None:
        """Validate non-empty metadata and positive dimensionality."""
        for field_name in ("provider", "name", "version"):
            if not getattr(self, field_name).strip():
                raise ValueError(f"{field_name} must not be empty")
        if self.dimensions <= 0:
            raise ValueError("dimensions must be a positive integer")


@dataclass(frozen=True, slots=True)
class ChunkForEmbedding:
    """Chunk awaiting embedding generation for a specific model."""

    chunk_id: int
    content: str
    content_hash: str


@dataclass(frozen=True, slots=True)
class GeneratedChunkEmbedding:
    """Generated embedding vector bound to a chunk and its content hash."""

    chunk_id: int
    content_hash: str
    embedding: tuple[float, ...]


@dataclass(frozen=True, slots=True)
class EmbeddingStepOutcome:
    """Result of syncing embeddings for one document version and model."""

    source_id: str
    document_version_id: int
    model_id: int
    generated_count: int
    reused_count: int


@dataclass(frozen=True, slots=True)
class DocumentVersionTarget:
    """Existing `document_version` row targeted for embedding generation."""

    document_version_id: int
    source_id: str
    status: str


@dataclass(frozen=True, slots=True)
class CorpusEmbeddingSummary:
    """Aggregated outcome of embedding existing ingested document versions."""

    model_id: int
    versions_processed: int
    total_generated: int
    total_reused: int
    activated: bool
    outcomes: tuple[EmbeddingStepOutcome, ...]


class EmbeddingModel(Protocol):
    """Port implemented by embedding adapters in `infrastructure`."""

    @property
    def model_info(self) -> EmbeddingModelInfo:
        """Return metadata for the model producing the vectors."""
        ...

    def embed(self, texts: Sequence[str]) -> list[tuple[float, ...]]:
        """Encode each text into a vector matching `model_info.dimensions`."""
        ...


class EmbeddingRepository(Protocol):
    """Persistence port for versioned `embedding_model` and `chunk_embedding` rows."""

    def ensure_model(
        self,
        info: EmbeddingModelInfo,
        *,
        status: EmbeddingModelStatus = EmbeddingModelStatus.BUILDING,
    ) -> int:
        """Return the `embedding_model.id` for `info`, inserting if absent."""
        ...

    def copy_reusable_embeddings(
        self,
        source_id: str,
        document_version_id: int,
        model_id: int,
    ) -> int:
        """Reuse prior vectors from the same source with matching `content_hash`."""
        ...

    def list_chunks_needing_embeddings(
        self,
        document_version_id: int,
        model_id: int,
    ) -> tuple[ChunkForEmbedding, ...]:
        """Return chunks lacking an up-to-date vector for `model_id`."""
        ...

    def save_chunk_embeddings(
        self,
        model_id: int,
        items: Sequence[GeneratedChunkEmbedding],
    ) -> int:
        """Persist generated embeddings with `content_hash` and timestamp."""
        ...


class CorpusEmbeddingTargetRepository(Protocol):
    """Persistence port for targeting existing versions and activating a model."""

    def list_document_versions(
        self,
        *,
        source_id: str | None = None,
        statuses: Sequence[str] | None = None,
    ) -> tuple[DocumentVersionTarget, ...]:
        """Return matching `document_version` entries ordered by id."""
        ...

    def activate_model(self, model_id: int) -> None:
        """Retire any prior active model and mark `model_id` as `active`."""
        ...
