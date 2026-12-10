"""PDF structure extraction adapter using `pdfminer.six` (HU-002-03, ADR 0002)."""

from collections import Counter
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from pdfminer.high_level import extract_pages
from pdfminer.layout import (
    LAParams,
    LTChar,
    LTComponent,
    LTTextContainer,
    LTTextLine,
)
from pdfminer.pdfdocument import PDFDocument, PDFNoOutlines
from pdfminer.pdfpage import PDFPage
from pdfminer.pdfparser import PDFParser
from pdfminer.pdftypes import PDFObjRef, resolve1

from easyoptics.domain.documents import ExtractedDocument, ExtractedSection

_NO_HEADINGS_WARNING = (
    "No headings detected in PDF document; text extracted without section hierarchy."
)
_HEADING_SIZE_RATIO = 1.15
_BOLD_HEADING_MAX_CHARS = 100
_HEADING_MAX_CHARS = 160
_HEADING_MAX_WORDS = 20
_BOLD_FONT_TOKENS = ("bold", "black", "heavy", "semibold", "demi")


@dataclass(frozen=True, slots=True)
class _TextLine:
    page: int
    text: str
    font_size: float
    is_bold: bool
    char_count: int


@dataclass(slots=True)
class _SectionAccumulator:
    section_path: tuple[str, ...]
    page_start: int
    page_end: int
    lines: list[str]
    line_pages: list[int] = field(default_factory=list)

    def add_line(self, text: str, page: int) -> None:
        self.page_end = page
        self.lines.append(text)
        self.line_pages.append(page)

    def to_domain(self) -> ExtractedSection:
        breaks: list[tuple[int, int]] = []
        offset = 0
        for text, page in zip(self.lines, self.line_pages, strict=True):
            if not breaks or breaks[-1][1] != page:
                breaks.append((offset, page))
            offset += len(text) + 1  # the "\n" that joins the lines
        return ExtractedSection(
            section_path=self.section_path,
            page_start=self.page_start,
            page_end=self.page_end,
            text="\n".join(self.lines),
            page_breaks=tuple(breaks),
        )


def _iter_text_lines(component: LTComponent) -> Iterator[LTTextLine]:
    if isinstance(component, LTTextLine):
        yield component
    elif isinstance(component, LTTextContainer):
        for child in component:
            yield from _iter_text_lines(child)


def _extract_line_metrics(line: LTTextLine) -> tuple[float, bool, int]:
    """Compute weighted font size, boldness, and non-space character count."""
    sizes: list[float] = []
    bold_chars = 0
    total_chars = 0
    for child in line:
        if isinstance(child, LTChar):
            text = child.get_text()
            if not text.strip():
                continue
            total_chars += 1
            sizes.append(round(float(child.size), 2))
            fontname = str(child.fontname).lower()
            if any(token in fontname for token in _BOLD_FONT_TOKENS):
                bold_chars += 1
    if not sizes:
        return 0.0, False, 0
    dominant_size = Counter(sizes).most_common(1)[0][0]
    is_bold = bold_chars * 2 >= total_chars
    return dominant_size, is_bold, total_chars


def _normalize_title(text: str) -> str:
    return " ".join(text.split())


def _extract_outlines(path: Path) -> dict[tuple[int, str], int]:
    """Return a map `(page_number, normalized_title) -> outline_level`."""
    outlines: dict[tuple[int, str], int] = {}
    with path.open("rb") as handle:
        parser = PDFParser(handle)
        document = PDFDocument(parser)
        page_id_to_number: dict[int, int] = {
            page.pageid: idx
            for idx, page in enumerate(PDFPage.create_pages(document), start=1)
            if isinstance(page.pageid, int)
        }
        try:
            raw_outlines: Iterable[tuple[int, str, Any, Any, Any]] = (
                document.get_outlines()
            )
        except PDFNoOutlines:
            return outlines

        for level, title, dest, _action, _se in raw_outlines:
            page_num = _resolve_outline_page(dest, page_id_to_number)
            cleaned = _normalize_title(title)
            if page_num is not None and cleaned:
                outlines[(page_num, cleaned.casefold())] = level
    return outlines


def _resolve_outline_page(dest: Any, page_id_to_number: dict[int, int]) -> int | None:
    resolved = resolve1(dest)
    if isinstance(resolved, list) and resolved:
        first = resolved[0]
        if isinstance(first, PDFObjRef):
            return page_id_to_number.get(first.objid)
    return None


def _estimate_body_font_size(lines: list[_TextLine]) -> float:
    """Estimate the body text font size weighted by character count."""
    weights: Counter[float] = Counter()
    for line in lines:
        if line.font_size > 0 and line.char_count > 0:
            weights[line.font_size] += line.char_count
    if not weights:
        return 0.0
    return weights.most_common(1)[0][0]


def _is_heading_text(text: str, *, allow_terminal_period: bool) -> bool:
    if not text or len(text) > _HEADING_MAX_CHARS:
        return False
    if len(text.split()) > _HEADING_MAX_WORDS:
        return False
    if text.endswith((",", ";")):
        return False
    if not allow_terminal_period and text.endswith("."):
        return False
    return True


def _detect_heading_level(
    line: _TextLine,
    body_size: float,
    size_to_level: dict[float, int],
    outlines: dict[tuple[int, str], int],
) -> int | None:
    normalized = _normalize_title(line.text)
    outline_level = outlines.get((line.page, normalized.casefold()))
    if outline_level is not None:
        return outline_level

    if line.font_size in size_to_level and _is_heading_text(
        normalized, allow_terminal_period=True
    ):
        return size_to_level[line.font_size]

    if (
        line.is_bold
        and body_size > 0
        and line.font_size >= body_size * 0.98
        and len(normalized) <= _BOLD_HEADING_MAX_CHARS
        and _is_heading_text(normalized, allow_terminal_period=False)
    ):
        return (max(size_to_level.values()) + 1) if size_to_level else 1

    return None


class PdfMinerLoader:
    """Extract structured sections and page ranges from PDF files."""

    def __init__(self, laparams: LAParams | None = None) -> None:
        """Initialize the loader with optional `pdfminer` layout parameters."""
        self._laparams = laparams or LAParams()

    def load(self, path: Path) -> ExtractedDocument:
        """Load `path` and extract sections with heading paths and page numbers."""
        if not path.is_file():
            raise FileNotFoundError(f"PDF file not found: {path}")

        outlines = _extract_outlines(path)
        lines: list[_TextLine] = []
        page_count = 0

        for page_num, page in enumerate(
            extract_pages(str(path), laparams=self._laparams), start=1
        ):
            page_count = page_num
            for element in page:
                for raw_line in _iter_text_lines(element):
                    text = _normalize_title(raw_line.get_text())
                    if not text:
                        continue
                    font_size, is_bold, char_count = _extract_line_metrics(raw_line)
                    lines.append(
                        _TextLine(
                            page=page_num,
                            text=text,
                            font_size=font_size,
                            is_bold=is_bold,
                            char_count=char_count,
                        )
                    )

        body_size = _estimate_body_font_size(lines)
        larger_sizes = sorted(
            {
                line.font_size
                for line in lines
                if body_size > 0
                and line.font_size >= body_size * _HEADING_SIZE_RATIO
                and _is_heading_text(line.text, allow_terminal_period=True)
            },
            reverse=True,
        )
        size_to_level = {size: idx for idx, size in enumerate(larger_sizes, start=1)}

        heading_stack: list[tuple[int, str]] = []
        sections: list[_SectionAccumulator] = []
        current: _SectionAccumulator | None = None
        has_headings = False

        for line in lines:
            level = _detect_heading_level(line, body_size, size_to_level, outlines)
            if level is not None:
                has_headings = True
                while heading_stack and heading_stack[-1][0] >= level:
                    heading_stack.pop()
                heading_stack.append((level, line.text))
                new_path = tuple(title for _, title in heading_stack)
                if current is not None and current.lines:
                    sections.append(current)
                current = _SectionAccumulator(
                    section_path=new_path,
                    page_start=line.page,
                    page_end=line.page,
                    lines=[],
                )
                continue

            if current is None:
                current = _SectionAccumulator(
                    section_path=tuple(title for _, title in heading_stack),
                    page_start=line.page,
                    page_end=line.page,
                    lines=[],
                )
            current.add_line(line.text, line.page)

        if current is not None and (current.lines or current.section_path):
            sections.append(current)

        warnings: tuple[str, ...] = () if has_headings else (_NO_HEADINGS_WARNING,)

        return ExtractedDocument(
            source_path=str(path),
            page_count=page_count,
            sections=tuple(sec.to_domain() for sec in sections),
            has_headings=has_headings,
            warnings=warnings,
        )
