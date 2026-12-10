"""Domain types and port for structured PDF extraction (ADR 0002, HU-002-03)."""

from dataclasses import dataclass
from pathlib import Path
from typing import Protocol


@dataclass(frozen=True, slots=True)
class ExtractedTable:
    """Table detected on a specific page of a PDF document."""

    page: int
    rows: tuple[tuple[str, ...], ...]


@dataclass(frozen=True, slots=True)
class ExtractedSection:
    """Contiguous document section with heading path, page range, text, and tables."""

    section_path: tuple[str, ...]
    page_start: int
    page_end: int
    text: str
    tables: tuple[ExtractedTable, ...] = ()
    # `(offset, page)` pairs in order: the text from `offset` on is on `page`,
    # until the next pair. Empty when unknown: then the whole section range
    # applies to every fragment (#204).
    page_breaks: tuple[tuple[int, int], ...] = ()


@dataclass(frozen=True, slots=True)
class ExtractedDocument:
    """Structured content extracted from a PDF file."""

    source_path: str
    page_count: int
    sections: tuple[ExtractedSection, ...]
    has_headings: bool
    warnings: tuple[str, ...] = ()


class PdfLoader(Protocol):
    """Port implemented by PDF extraction adapters in `infrastructure`."""

    def load(self, path: Path) -> ExtractedDocument:
        """Extract structured sections and page numbers from `path`."""
        ...
