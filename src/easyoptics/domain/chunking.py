"""Domain types and port for section-based document chunking (ADR 0002, HU-002-04)."""

import hashlib
from collections.abc import Sequence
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


_PATH_SEPARATOR = "\x1f"  # cannot appear in a heading, unlike " > "


def content_sha256(chunks: Sequence[TextChunk]) -> str:
    """Fingerprint the text and sections of a document version (#206, #205).

    SHA-256 of one line per chunk in `chunk_index` order: its `content_hash`, a
    tab and its section path. A PDF whose text or section paths change gets a
    new version for review. Versions loaded before #205 keep the value of the
    migration of #206, which covered the text only.
    """
    ordered = sorted(chunks, key=lambda chunk: chunk.chunk_index)
    joined = "\n".join(
        f"{chunk.content_hash}\t{_PATH_SEPARATOR.join(chunk.section_path)}"
        for chunk in ordered
    )
    return hashlib.sha256(joined.encode("utf-8")).hexdigest()


class DocumentChunker(Protocol):
    """Port implemented by chunking strategies in `infrastructure`."""

    def chunk(
        self, source_id: str, document: ExtractedDocument
    ) -> tuple[TextChunk, ...]:
        """Split `document` into section-bounded `TextChunk` entries."""
        ...
