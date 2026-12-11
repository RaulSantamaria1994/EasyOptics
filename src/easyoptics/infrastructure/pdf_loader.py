"""PDF structure extraction adapter using `pdfminer.six` (HU-002-03, ADR 0002).

Headings are found by layout and style, not by font size alone (#205):

- The title is the largest text on page 1 that is followed by its author line.
  It is the root of every section path. What comes before it (journal name,
  issue) and after it (authors, affiliations) is text, not headings.
- Another heading stands alone in its text box, or opens a paragraph in its own
  style and ends with a period (a run-in heading, which stays in the text).
- Its style is not the body text style, covers little of the document, and is
  at least nearly as large as the body text.
- It is not a running header or footer, an author or affiliation line, a
  caption, a reference, a lone number or letter, or a sentence fragment.
- A numbered heading ("2.1. Methods") must follow the numbering of the
  previous one; its depth gives its level. Other heading styles rank below,
  capitals first, then by size.
- Consecutive heading lines in the same style are one heading.
"""

import re
from collections import Counter
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any, Protocol

from pdfminer.layout import (
    LAParams,
    LTChar,
    LTComponent,
    LTTextBox,
    LTTextContainer,
    LTTextLine,
)
from pdfminer.pdfdocument import PDFDocument, PDFNoOutlines
from pdfminer.pdfpage import PDFPage
from pdfminer.pdfparser import PDFParser
from pdfminer.pdftypes import PDFObjRef, resolve1

from easyoptics.domain.documents import ExtractedDocument, ExtractedSection
from easyoptics.infrastructure.pdf_layout import extract_pages

_NO_HEADINGS_WARNING = (
    "No headings detected in PDF document; text extracted without section hierarchy."
)
_HEADING_MAX_CHARS = 160
_HEADING_MAX_WORDS = 20
# A heading style covers at most this share of the document's characters.
_HEADING_STYLE_MAX_SHARE = 0.03
# A heading is at least this fraction of the body text size.
_HEADING_MIN_SIZE_RATIO = 0.9
# The title is at least this many times the body text size.
_TITLE_MIN_SIZE_RATIO = 1.15
# Running headers and footers sit in these top and bottom page bands and repeat
# on at least this many pages.
_RUNNING_BAND = 0.1
_RUNNING_MIN_PAGES = 3
# The title is followed by its author line within this many lines, and is on
# one of the first pages (some PDFs open with a repository cover page).
_TITLE_AUTHOR_WINDOW = 2
_TITLE_MAX_PAGE = 3
_TITLE_MIN_WORDS = 3
_NUMBER_MAX_DEPTH = 5
_NUMBER_MAX_VALUE = 30
# Boxes on one row (#217), as fractions of the page: pdfminer splits a printed
# line into boxes up to 0.02 apart; table cells measured 0.03 or more apart.
_ROW_TOLERANCE = 0.003
_ROW_MAX_GAP = 0.02
_GUTTER = 0.5
_GUTTER_MARGIN = 0.01

_BOLD_STYLE = re.compile(r"bold|black|heavy|semibold|demi|(?:^|[-_,])bd", re.I)
_NUMBERED = re.compile(r"^(\d+(?:\.\d+)*)\.?\s+\S")
_WORD = re.compile(r"[^\W\d_]{3,}")
_CAPTION = re.compile(r"(?:Table|Figure|Fig\.|Box)\s*\d", re.I)
_AFFILIATION = re.compile(
    r"\b(?:Universit|Universidad|Department|Institute|School of|Hospital|College"
    r"|Faculty|Centre|Center|Laboratory)|@|\(cid:\d+\)",
    re.I,
)
# A name followed by superscript affiliation marks: "Wolffsohn13",
# "Ian Morgan,7,8", "Zeri k, a" or "Wolffsohn a, *".
_AUTHOR_MARK = re.compile(
    r"[A-Z][\w'’-]+(?:,?\d[\d,–-]*\b|\s[a-z](?:\s?,\s?(?:[a-z]|\*))*(?:,|$)|\s?,\s?\*)"
)
_REFERENCES_HEADING = re.compile(r"(?:\d+\.?\s+)?(?:references|bibliography)", re.I)
# A full stop that ends a sentence inside the line, not a section number's.
_SENTENCE_BREAK = re.compile(r"(?<![\d.])\.\s+[A-Z][a-z]")
# The journal issue line: "IOVS | Special Issue | Vol. 60 | No. 3".
_ISSUE_LINE = re.compile(r"\|| j |\bVol\.\s?\d|\bNo\.\s?\d")
# A reference entry: a surname followed by its initials ("Turnbull PR,").
_REFERENCE = re.compile(r"\b[A-Z][\w'’¨-]+ [A-Z]{1,3}[,.]")


@dataclass(frozen=True, slots=True)
class _TextLine:
    page: int
    text: str
    font_size: float
    font_name: str
    char_count: int
    box_id: int
    box_lines: int
    index_in_box: int
    top: float  # Top of the line as a fraction of the page height.
    bottom: float
    lead_text: str  # The opening run of characters in one style.
    lead_style: tuple[str, float]
    left: float = 0.0  # Left edge as a fraction of the page width.
    right: float = 1.0

    @property
    def style(self) -> tuple[str, float]:
        return self.font_name, self.font_size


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


@dataclass(frozen=True, slots=True)
class _Heading:
    first: int  # Index of the first line of the heading.
    last: int  # Index of its last line; a split heading spans several lines.
    text: str
    level: int
    in_text: bool = False  # A run-in heading also stays in the section text.
    number: tuple[int, ...] | None = None


class _StyleCheck(Protocol):
    def __call__(self, style: tuple[str, float], *, numbered: bool) -> bool: ...


@dataclass(frozen=True, slots=True)
class _Candidate:
    first: int
    last: int
    text: str
    style: tuple[str, float]
    number: tuple[int, ...] | None
    kind: str  # "title", "outline", "numbered" or "styled"
    outline_level: int = 0
    in_text: bool = False


def _iter_text_lines(component: LTComponent) -> Iterator[LTTextLine]:
    if isinstance(component, LTTextLine):
        yield component
    elif isinstance(component, LTTextContainer):
        for child in component:
            yield from _iter_text_lines(child)


def _font_style(fontname: str) -> str:
    """Return the font name without its subset prefix ("ABCDEF+Name")."""
    return fontname.split("+", 1)[-1]


def _line_styles(
    line: LTTextLine,
) -> tuple[tuple[str, float], int, str, tuple[str, float]]:
    """Return the dominant style, character count and opening run of a line."""
    styles: Counter[tuple[str, float]] = Counter()
    lead: list[str] = []
    lead_style: tuple[str, float] | None = None
    lead_open = True
    for child in line:
        if not isinstance(child, LTChar):
            if lead_open and lead:
                lead.append(child.get_text())
            continue
        text = child.get_text()
        style = (_font_style(str(child.fontname)), round(float(child.size), 2))
        if text.strip():
            styles[style] += 1
            if lead_style is None:
                lead_style = style
            elif style != lead_style:
                lead_open = False
        if lead_open and (lead or text.strip()):
            lead.append(text)
    if not styles or lead_style is None:
        return ("", 0.0), 0, "", ("", 0.0)
    return (
        styles.most_common(1)[0][0],
        sum(styles.values()),
        _normalize_title("".join(lead)),
        lead_style,
    )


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


def _read_lines(path: Path, laparams: LAParams) -> tuple[list[_TextLine], int]:
    """Return every non-empty line in reading order, with its text box."""
    lines: list[_TextLine] = []
    page_count = 0
    box_id = 0
    for page_num, page in enumerate(extract_pages(path, laparams), start=1):
        page_count = page_num
        height = float(page.height) or 1.0
        width = float(page.width) or 1.0
        for element in page:
            raw_lines = [
                line
                for line in _iter_text_lines(element)
                if _normalize_title(line.get_text())
            ]
            if not raw_lines:
                continue
            box_id += 1
            in_box = len(raw_lines) if isinstance(element, LTTextBox) else 1
            for index, raw_line in enumerate(raw_lines):
                style, char_count, lead_text, lead_style = _line_styles(raw_line)
                lines.append(
                    _TextLine(
                        page=page_num,
                        text=_normalize_title(raw_line.get_text()),
                        font_size=style[1],
                        font_name=style[0],
                        char_count=char_count,
                        box_id=box_id,
                        box_lines=in_box,
                        index_in_box=index if in_box > 1 else 0,
                        top=float(raw_line.y1) / height,
                        bottom=float(raw_line.y0) / height,
                        lead_text=lead_text,
                        lead_style=lead_style,
                        left=float(raw_line.x0) / width,
                        right=float(raw_line.x1) / width,
                    )
                )
    return _join_row_fragments(lines), page_count


def _same_row(a: _TextLine, b: _TextLine) -> bool:
    return a.page == b.page and abs(a.bottom - b.bottom) < _ROW_TOLERANCE


def _merge(left: _TextLine, right: _TextLine, host: _TextLine) -> _TextLine:
    """Join two pieces of one printed line, keeping the box of `host`."""
    lead_text, lead_style = left.lead_text, left.lead_style
    if left.lead_text == left.text and right.lead_style == left.lead_style:
        lead_text = f"{left.lead_text} {right.lead_text}"
    if left.style == right.style or left.char_count >= right.char_count:
        font_name, font_size = left.style
    else:
        font_name, font_size = right.style
    return replace(
        host,
        text=f"{left.text} {right.text}",
        font_name=font_name,
        font_size=font_size,
        char_count=left.char_count + right.char_count,
        lead_text=lead_text,
        lead_style=lead_style,
        left=left.left,
        right=right.right,
    )


def _join_row_fragments(lines: list[_TextLine]) -> list[_TextLine]:
    """Join the boxes pdfminer split one printed line into (#217).

    A one-line box joins the box beside it on the same row when the gap is at
    most `_ROW_MAX_GAP`; two boxes of several lines are never joined.
    """
    merged = list(lines)
    alive = [True] * len(lines)
    changed = True
    while changed:
        changed = False
        rows: dict[tuple[int, int], list[int]] = {}
        for index, line in enumerate(merged):
            if alive[index]:
                key = (line.page, round(line.bottom / _ROW_TOLERANCE))
                rows.setdefault(key, []).append(index)
        for row in rows.values():
            row.sort(key=lambda i: merged[i].left)
            for a, b in zip(row, row[1:], strict=False):
                if not (alive[a] and alive[b]):
                    continue
                left, right = merged[a], merged[b]
                gap = right.left - left.right
                single_left, single_right = left.box_lines == 1, right.box_lines == 1
                if (
                    not _same_row(left, right)
                    or not -_ROW_TOLERANCE <= gap <= _ROW_MAX_GAP
                ):
                    continue
                if not (single_left or single_right):
                    continue
                if (_half(left), _half(right)) == (0, 1):
                    continue  # two columns, not one line
                keep = a if not single_left or (single_right and a < b) else b
                drop = b if keep == a else a
                merged[keep] = _merge(left, right, merged[keep])
                alive[drop] = False
                changed = True
    return [line for index, line in enumerate(merged) if alive[index]]


def _directly_below(line: _TextLine, following: _TextLine) -> bool:
    """The next line of a heading starts within one line height below it."""
    height = line.top - line.bottom
    return line.bottom - following.top <= height


def _half(line: _TextLine) -> int:
    """0 for the left column, 1 for the right one, 2 across the gutter."""
    if line.right <= _GUTTER + _GUTTER_MARGIN:
        return 0
    if line.left >= _GUTTER - _GUTTER_MARGIN:
        return 1
    return 2


def _in_table_row(index: int, lines: Sequence[_TextLine]) -> bool:
    """A line with another box beside it in its own column is a table cell."""
    line = lines[index]
    return any(
        other is not line
        and other.box_id != line.box_id
        and _same_row(other, line)
        and (2 in (_half(other), _half(line)) or _half(other) == _half(line))
        for other in _page_lines(index, lines)
    )


def _page_lines(index: int, lines: Sequence[_TextLine]) -> Iterator[_TextLine]:
    """The lines on the page of `lines[index]`; table cells come in any order."""
    page = lines[index].page
    start = index
    while start > 0 and lines[start - 1].page == page:
        start -= 1
    end = index
    while end + 1 < len(lines) and lines[end + 1].page == page:
        end += 1
    yield from lines[start : end + 1]


def _running_lines(lines: Sequence[_TextLine]) -> set[int]:
    """Indexes of running headers and footers: same text and style at the edge."""
    pages_by_key: dict[tuple[str, tuple[str, float]], set[int]] = {}
    keys: dict[int, tuple[str, tuple[str, float]]] = {}
    for index, line in enumerate(lines):
        if line.top >= 1 - _RUNNING_BAND or line.bottom <= _RUNNING_BAND:
            key = (re.sub(r"\d+", "#", line.text.casefold()), line.style)
            keys[index] = key
            pages_by_key.setdefault(key, set()).add(line.page)
    return {
        index
        for index, key in keys.items()
        if len(pages_by_key[key]) >= _RUNNING_MIN_PAGES
    }


def _is_author_or_affiliation(text: str) -> bool:
    return bool(
        _AFFILIATION.search(text)
        or _AUTHOR_MARK.search(text)
        or _REFERENCE.search(text)
    )


def _is_heading_text(text: str) -> bool:
    """Shape of a heading: short, has a real word, not a sentence or caption."""
    if not text or len(text) > _HEADING_MAX_CHARS:
        return False
    if len(text.split()) > _HEADING_MAX_WORDS or not _WORD.search(text):
        return False
    if not (text[0].isupper() or text[0].isdigit()):
        return False
    if text.endswith((",", ";", ".", ":")) or _CAPTION.match(text):
        return False
    if ";" in text or _ISSUE_LINE.search(text) or _SENTENCE_BREAK.search(text):
        return False
    return not _is_author_or_affiliation(text)


def _section_number(text: str) -> tuple[int, ...] | None:
    """The section number of `text` ("2.1. Methods" -> (2, 1)), or `None`."""
    match = _NUMBERED.match(text)
    if match is None:
        return None
    rest = text[match.end(1) :].lstrip(". ")
    parts = tuple(int(part) for part in match.group(1).split("."))
    if not rest[:1].isupper() or len(parts) > _NUMBER_MAX_DEPTH:
        return None
    if any(part > _NUMBER_MAX_VALUE for part in parts):
        return None
    return parts


def _follows(number: tuple[int, ...], previous: tuple[int, ...] | None) -> bool:
    """A section number comes after `previous` without skipping a chapter."""
    if previous is None:
        return number[0] <= 2
    return number > previous and number[0] - previous[0] <= 1


def _find_title(
    lines: Sequence[_TextLine], body_size: float, excluded: set[int]
) -> tuple[int, int] | None:
    """Return the first and last line of the title, if any.

    The title is the largest text of the first pages that is followed by its
    author line; without an author line, the largest text of page 1.
    """
    first_page = [
        i
        for i, line in enumerate(lines)
        if line.page <= _TITLE_MAX_PAGE
        and i not in excluded
        and _WORD.search(line.text)
        and not _is_author_or_affiliation(line.text)
    ]
    sizes = sorted(
        {
            lines[i].font_size
            for i in first_page
            if lines[i].font_size >= body_size * _TITLE_MIN_SIZE_RATIO
        },
        reverse=True,
    )
    candidates: list[tuple[int, int]] = []
    for size in sizes:
        for start in (i for i in first_page if lines[i].font_size == size):
            end = start
            while (
                end + 1 < len(lines)
                and lines[end + 1].page == lines[start].page
                and lines[end + 1].style == lines[start].style
                and not _is_author_or_affiliation(lines[end + 1].text)
            ):
                end += 1
            text = _join([lines[i].text for i in range(start, end + 1)])
            words = len(re.findall(r"[^\W_]+", text))
            if words < _TITLE_MIN_WORDS or _section_number(text) is not None:
                continue
            if lines[start].page == 1:
                candidates.append((start, end))
            window = lines[end + 1 : end + 1 + _TITLE_AUTHOR_WINDOW]
            if any(_AUTHOR_MARK.search(line.text) for line in window):
                return start, end
    return candidates[0] if candidates else None


def _join(texts: Sequence[str]) -> str:
    """Join the lines of a heading, mending words split with a hyphen."""
    joined = texts[0]
    for text in texts[1:]:
        if joined.endswith(text):
            continue  # the same title, or its end, printed twice
        if joined.endswith("-") and text[:1].islower():
            joined = joined[:-1] + text
        else:
            joined = f"{joined} {text}"
    return joined


def _find_headings(
    lines: Sequence[_TextLine], outlines: dict[tuple[int, str], int]
) -> list[_Heading]:
    """Return the headings of the document in reading order."""
    style_chars: Counter[tuple[str, float]] = Counter()
    for line in lines:
        if line.char_count:
            style_chars[line.style] += line.char_count
    total_chars = sum(style_chars.values())
    if not total_chars:
        return []
    body_style = style_chars.most_common(1)[0][0]
    body_size = body_style[1]

    def heading_style(style: tuple[str, float], *, numbered: bool) -> bool:
        """A numbered heading needs only a style of its own; others a rare one."""
        return (
            style != body_style
            and style[1] >= body_size * _HEADING_MIN_SIZE_RATIO
            and (
                numbered or style_chars[style] <= total_chars * _HEADING_STYLE_MAX_SHARE
            )
        )

    excluded = _running_lines(lines)
    found: list[_Candidate] = []
    title = _find_title(lines, body_size, excluded)
    if title is not None:
        start, end = title
        found.append(
            _Candidate(
                first=start,
                last=end,
                text=_join([lines[i].text for i in range(start, end + 1)]),
                style=lines[start].style,
                number=None,
                kind="title",
            )
        )
        excluded |= set(range(end + 1))

    last_number: tuple[int, ...] | None = None
    references_style: tuple[str, float] | None = None
    index = 0
    while index < len(lines):
        line = lines[index]
        if index in excluded:
            index += 1
            continue
        outline_level = outlines.get((line.page, line.text.casefold()))
        if outline_level is not None:
            found.append(
                _Candidate(
                    first=index,
                    last=index,
                    text=line.text,
                    style=line.style,
                    number=None,
                    kind="outline",
                    outline_level=outline_level,
                )
            )
            index += 1
            continue
        candidate = _run_in_heading(index, lines, heading_style) or _whole_heading(
            index, lines, excluded, heading_style
        )
        if (
            candidate is not None
            and references_style is not None
            and candidate.style != references_style
        ):
            candidate = None  # reference entries after "References"
        if candidate is not None and candidate.number is not None:
            if _follows(candidate.number, last_number):
                last_number = candidate.number
            else:
                candidate = None
        if candidate is None:
            index += 1
            continue
        if _REFERENCES_HEADING.fullmatch(candidate.text):
            references_style = candidate.style
        found.append(candidate)
        index = candidate.last + 1
    return _assign_levels(found)


def _run_in_heading(
    index: int,
    lines: Sequence[_TextLine],
    heading_style: _StyleCheck,
) -> _Candidate | None:
    """A paragraph that opens with its heading: "Genetics. Several studies…"."""
    line = lines[index]
    lead = line.lead_text
    if line.index_in_box != 0 or not lead.endswith(".") or lead == line.text:
        return None
    text = lead.rstrip(".").rstrip()
    number = _section_number(text)
    if not heading_style(line.lead_style, numbered=number is not None):
        return None
    if not _is_heading_text(text):
        return None
    return _Candidate(
        first=index,
        last=index,
        text=text,
        style=line.lead_style,
        number=number,
        kind="numbered" if number else "styled",
        in_text=True,
    )


def _split_run_in_heading(
    index: int, box: Sequence[_TextLine], heading_style: _StyleCheck
) -> _Candidate | None:
    """A run-in heading that wraps onto the next line of its paragraph (#217).

    "The META-PM Classification of Myopic Macu-" then "lopathy. Recently…".
    """
    if len(box) < 2:
        return None
    line, following = box[0], box[1]
    lead = following.lead_text
    if (
        line.lead_text != line.text
        or following.lead_style != line.style
        or not lead.endswith(".")
        or lead == following.text
        or _section_number(lead) is not None
    ):
        return None
    text = _join([line.text, lead.rstrip(".").rstrip()])
    number = _section_number(text)
    if not heading_style(line.style, numbered=number is not None):
        return None
    if not _is_heading_text(text):
        return None
    return _Candidate(
        first=index,
        last=index + 1,
        text=text,
        style=line.style,
        number=number,
        kind="numbered" if number else "styled",
        in_text=True,
    )


def _whole_heading(
    index: int,
    lines: Sequence[_TextLine],
    excluded: set[int],
    heading_style: _StyleCheck,
) -> _Candidate | None:
    """A heading that is its whole text box, possibly over several lines."""
    line = lines[index]
    box = lines[index : index + line.box_lines] if line.index_in_box == 0 else []
    split = _split_run_in_heading(index, box, heading_style)
    if split is not None:
        return split
    alone = line.box_lines == 1 or (
        len(box) > 1
        and (
            box[1].style != line.style
            or (
                all(other.style == line.style for other in box)
                and _is_heading_text(_join([other.text for other in box]))
            )
        )
    )
    numbered = _section_number(line.text) is not None
    if not alone or not heading_style(line.style, numbered=numbered):
        return None
    if not _is_heading_text(line.text) or _in_table_row(index, lines):
        return None
    end = index
    while end + 1 < len(lines):
        following = lines[end + 1]
        same_box = following.box_id == lines[end].box_id
        if (
            following.page != line.page
            or _same_row(following, lines[end])
            or not _directly_below(lines[end], following)
            or following.style != line.style
            or end + 1 in excluded
            or not (same_box or following.box_lines == 1)
            or _section_number(following.text) is not None
            or not following.text[:1].isalpha()
            or _is_author_or_affiliation(following.text)
            or not _is_heading_text(
                _join([lines[i].text for i in range(index, end + 2)])
            )
        ):
            break
        end += 1
    text = _join([lines[i].text for i in range(index, end + 1)])
    number = _section_number(text)
    return _Candidate(
        first=index,
        last=end,
        text=text,
        style=line.style,
        number=number,
        kind="numbered" if number else "styled",
    )


def _is_capitals(text: str) -> bool:
    letters = [char for char in text if char.isalpha()]
    return (
        bool(letters) and sum(char.isupper() for char in letters) > len(letters) * 0.8
    )


def _assign_levels(found: Sequence[_Candidate]) -> list[_Heading]:
    """Level 1 is the title; numbers give depth; other styles rank below."""
    root = 1 if any(c.kind == "title" for c in found) else 0
    numbered_levels: dict[tuple[str, float], Counter[int]] = {}
    max_numbered = root
    for candidate in found:
        if candidate.number is not None:
            level = root + len(candidate.number)
            numbered_levels.setdefault(candidate.style, Counter())[level] += 1
            max_numbered = max(max_numbered, level)
    styled = [c for c in found if c.kind == "styled"]
    capitals = Counter(c.style for c in styled if _is_capitals(c.text))
    totals = Counter(c.style for c in styled)
    other_styles = sorted(
        {c.style for c in styled if c.style not in numbered_levels},
        key=lambda style: (
            capitals[style] * 2 <= totals[style],
            -style[1],
            not _BOLD_STYLE.search(style[0]),
            style[0],
        ),
    )
    rank = {style: position for position, style in enumerate(other_styles)}
    headings: list[_Heading] = []
    for candidate in found:
        if candidate.kind == "title":
            level = 1
        elif candidate.kind == "outline":
            level = root + candidate.outline_level
        elif candidate.number is not None:
            level = root + len(candidate.number)
        elif candidate.style in numbered_levels:
            level = numbered_levels[candidate.style].most_common(1)[0][0]
        else:
            level = max_numbered + 1 + rank[candidate.style]
        headings.append(
            _Heading(
                first=candidate.first,
                last=candidate.last,
                text=candidate.text,
                level=level,
                in_text=candidate.in_text,
                number=candidate.number,
            )
        )
    return headings


def _not_parent(parent: tuple[int, ...] | None, number: tuple[int, ...] | None) -> bool:
    """A numbered section is not the parent of a section of another chapter."""
    if parent is None or number is None:
        return False
    return number[: len(parent)] != parent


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
        lines, page_count = _read_lines(path, self._laparams)
        headings = _find_headings(lines, outlines)
        heading_at = {heading.first: heading for heading in headings}
        inside_heading = {
            index
            for heading in headings
            if not heading.in_text
            for index in range(heading.first + 1, heading.last + 1)
        }

        heading_stack: list[tuple[int, str, tuple[int, ...] | None]] = []
        sections: list[_SectionAccumulator] = []
        current: _SectionAccumulator | None = None

        for index, line in enumerate(lines):
            if index in inside_heading:
                continue  # a later line of a heading split over lines
            heading = heading_at.get(index)
            if heading is not None:
                while heading_stack and (
                    heading_stack[-1][0] >= heading.level
                    or _not_parent(heading_stack[-1][2], heading.number)
                ):
                    heading_stack.pop()
                heading_stack.append((heading.level, heading.text, heading.number))
                if current is not None and current.lines:
                    sections.append(current)
                current = _SectionAccumulator(
                    section_path=tuple(title for _, title, _ in heading_stack),
                    page_start=line.page,
                    page_end=line.page,
                    lines=[],
                )
                if not heading.in_text:
                    continue

            if current is None:
                current = _SectionAccumulator(
                    section_path=tuple(title for _, title, _ in heading_stack),
                    page_start=line.page,
                    page_end=line.page,
                    lines=[],
                )
            current.add_line(line.text, line.page)

        if current is not None and (current.lines or current.section_path):
            sections.append(current)

        has_headings = bool(headings)
        warnings: tuple[str, ...] = () if has_headings else (_NO_HEADINGS_WARNING,)

        return ExtractedDocument(
            source_path=str(path),
            page_count=page_count,
            sections=tuple(sec.to_domain() for sec in sections),
            has_headings=has_headings,
            warnings=warnings,
        )
