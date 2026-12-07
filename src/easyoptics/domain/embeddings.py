"""Domain entities and port for versioned text embeddings (ADR 0010, SEC-009)."""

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


class EmbeddingModel(Protocol):
    """Port implemented by embedding adapters in `infrastructure`."""

    @property
    def model_info(self) -> EmbeddingModelInfo:
        """Return metadata for the model producing the vectors."""
        ...

    def embed(self, texts: Sequence[str]) -> list[tuple[float, ...]]:
        """Encode each text into a vector matching `model_info.dimensions`."""
        ...
