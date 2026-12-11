"""Section-based document chunker (ADR 0002, HU-002-04)."""

import hashlib
from collections import Counter

from easyoptics.domain.chunking import (
    ChunkingConfig,
    TableHandling,
    TextChunk,
)
from easyoptics.domain.documents import (
    ExtractedDocument,
    ExtractedSection,
    ExtractedTable,
)


def _sha256_hex(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _section_digest(section_path: tuple[str, ...]) -> str:
    key = "\x1f".join(section_path) if section_path else "<root>"
    return _sha256_hex(key)[:8]


def _format_table_markdown(table: ExtractedTable) -> str:
    """Serialize an `ExtractedTable` as Markdown without splitting rows."""
    cleaned_rows = [
        [" ".join(cell.split()).replace("|", "\\|") for cell in row]
        for row in table.rows
    ]
    cleaned_rows = [row for row in cleaned_rows if any(row)]
    if not cleaned_rows:
        return ""
    width = max(len(row) for row in cleaned_rows)
    padded = [row + [""] * (width - len(row)) for row in cleaned_rows]
    lines = [
        "| " + " | ".join(padded[0]) + " |",
        "| " + " | ".join(["---"] * width) + " |",
    ]
    for row in padded[1:]:
        lines.append("| " + " | ".join(row) + " |")
    return "\n".join(lines)


def _find_split_end(text: str, start: int, limit: int) -> int:
    """Choose a natural split boundary at or before `limit`."""
    min_split = start + (limit - start) // 3
    for sep in ("\n\n", "\n", ". ", "? ", "! "):
        pos = text.rfind(sep, min_split, limit)
        if pos != -1:
            return pos + (1 if sep in (". ", "? ", "! ") else len(sep))
    space_pos = text.rfind(" ", start + 1, limit)
    if space_pos != -1:
        return space_pos
    return limit


def _next_overlap_start(text: str, start: int, end: int, overlap_chars: int) -> int:
    """Compute the next chunk start with overlap while guaranteeing progress."""
    if overlap_chars == 0:
        return end
    candidate = max(start + 1, end - overlap_chars)
    while candidate < end and text[candidate - 1] != " " and text[candidate] != " ":
        candidate += 1
    while candidate < end and text[candidate].isspace():
        candidate += 1
    return candidate if candidate < end else max(start + 1, end - overlap_chars)


def _stripped_span(text: str, start: int, end: int) -> tuple[int, int, str]:
    """Return `text[start:end]` without surrounding spaces, with its offsets."""
    raw = text[start:end]
    piece = raw.strip()
    lead = len(raw) - len(raw.lstrip())
    return start + lead, start + lead + len(piece), piece


def _split_spans(
    text: str, max_chars: int, overlap_chars: int
) -> list[tuple[int, int, str]]:
    """Split `text` into pieces of at most `max_chars` with `overlap_chars`.

    Each piece keeps its offsets in `text`, to know its pages (#204).
    """
    lead = len(text) - len(text.lstrip())
    normalized = text.strip()
    if not normalized:
        return []
    spans: list[tuple[int, int, str]] = []
    start = 0
    length = len(normalized)
    while start < length:
        if length - start <= max_chars:
            begin, end, tail = _stripped_span(normalized, start, length)
            if tail:
                spans.append((lead + begin, lead + end, tail))
            break
        end = _find_split_end(normalized, start, start + max_chars)
        begin, stop, piece = _stripped_span(normalized, start, end)
        if piece:
            spans.append((lead + begin, lead + stop, piece))
        start = _next_overlap_start(normalized, start, end, overlap_chars)
        while start < length and normalized[start].isspace():
            start += 1
    return spans


def _pages_of_span(section: ExtractedSection, start: int, end: int) -> tuple[int, int]:
    """Return the pages on which `section.text[start:end]` lies."""
    if not section.page_breaks:
        return section.page_start, section.page_end
    first = last = section.page_breaks[0][1]
    for offset, page in section.page_breaks:
        if offset <= start:
            first = page
        if offset < end:
            last = page
    return first, last


def _section_fragments(
    section: ExtractedSection, config: ChunkingConfig
) -> list[tuple[int, int, str]]:
    """Produce `(page_start, page_end, content)` fragments for one section."""
    spans = _split_spans(section.text, config.max_chars, config.overlap_chars)
    fragments: list[tuple[int, int, str]] = [
        (*_pages_of_span(section, start, end), piece) for start, end, piece in spans
    ]

    if config.table_handling is TableHandling.EXCLUDE:
        return fragments

    tables_md = [
        (table.page, _format_table_markdown(table)) for table in section.tables
    ]
    tables_md = [(page, md) for page, md in tables_md if md]

    if config.table_handling is TableHandling.SEPARATE:
        for page, md in tables_md:
            fragments.append((page, page, md))
        return fragments

    # KEEP_INTACT: attach a table to the trailing text fragment if it fits,
    # otherwise emit the whole table as its own fragment inside the section.
    for page, md in tables_md:
        if fragments:
            prev_start, prev_end, prev_text = fragments[-1]
            combined = f"{prev_text}\n\n{md}"
            if len(combined) <= config.max_chars:
                fragments[-1] = (min(prev_start, page), max(prev_end, page), combined)
                continue
        fragments.append((page, page, md))
    return fragments


class SectionChunker:
    """Split an `ExtractedDocument` into section-bounded `TextChunk` entries."""

    def __init__(self, config: ChunkingConfig | None = None) -> None:
        """Initialize the chunker with optional `ChunkingConfig`."""
        self._config = config or ChunkingConfig()

    @property
    def config(self) -> ChunkingConfig:
        """Return the active chunking configuration."""
        return self._config

    def chunk(
        self, source_id: str, document: ExtractedDocument
    ) -> tuple[TextChunk, ...]:
        """Split `document` into chunks without crossing section boundaries."""
        if not source_id.strip():
            raise ValueError("source_id must not be empty")

        section_counts: Counter[str] = Counter()
        chunks: list[TextChunk] = []

        for section in document.sections:
            digest = _section_digest(section.section_path)
            occurrence = section_counts[digest]
            section_counts[digest] += 1

            fragments = _section_fragments(section, self._config)
            for sub_index, (page_start, page_end, content) in enumerate(fragments):
                chunks.append(
                    TextChunk(
                        stable_id=f"{source_id}:{digest}:{occurrence}:{sub_index}",
                        chunk_index=len(chunks),
                        section_path=section.section_path,
                        page_start=page_start,
                        page_end=page_end,
                        content=content,
                        content_hash=_sha256_hex(content),
                    )
                )

        return tuple(chunks)
