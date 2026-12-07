"""Domain types and port for section-based document chunking (ADR 0002, HU-002-04)."""

from dataclasses import dataclass
from enum import StrEnum
from typing import Protocol

from easyoptics.domain.documents import ExtractedDocument

PROVISIONAL_MAX_CHARS = 1500
PROVISIONAL_OVERLAP_CHARS = 200


class TableHandling(StrEnum):
    """Strategies for handling tables extracted from a document section."""

    KEEP_INTACT = "keep_intact"
    SEPARATE = "separate"
    EXCLUDE = "exclude"


@dataclass(frozen=True, slots=True)
class ChunkingConfig:
    """Configurable chunking parameters with provisional defaults until F4."""

    max_chars: int = PROVISIONAL_MAX_CHARS
    overlap_chars: int = PROVISIONAL_OVERLAP_CHARS
    table_handling: TableHandling = TableHandling.KEEP_INTACT

    def __post_init__(self) -> None:
        """Validate chunk size and overlap bounds."""
        if self.max_chars <= 0:
            raise ValueError("max_chars must be a positive integer")
        if self.overlap_chars < 0:
            raise ValueError("overlap_chars must be non-negative")
        if self.overlap_chars >= self.max_chars:
            raise ValueError("overlap_chars must be strictly less than max_chars")


@dataclass(frozen=True, slots=True)
class TextChunk:
    """Single retrievable fragment belonging to exactly one section."""

    stable_id: str
    chunk_index: int
    section_path: tuple[str, ...]
    page_start: int
    page_end: int
    content: str
    content_hash: str


class DocumentChunker(Protocol):
    """Port implemented by chunking strategies in `infrastructure`."""

    def chunk(
        self, source_id: str, document: ExtractedDocument
    ) -> tuple[TextChunk, ...]:
        """Split `document` into section-bounded `TextChunk` entries."""
        ...
