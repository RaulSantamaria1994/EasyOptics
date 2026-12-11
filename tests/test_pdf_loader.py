from pathlib import Path
from typing import cast

import pytest

from easyoptics.domain.documents import ExtractedDocument, PdfLoader
from easyoptics.infrastructure.pdf_loader import PdfMinerLoader


def _escape_pdf_text(text: str) -> str:
    return text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


Segment = tuple[str, int, str]
# A line is one segment, several segments in different fonts, or either with
# the gap to the next line ("tight" keeps the lines in one text box).
# A row places segments at given x positions on one line: ("row", [(x, segment)]).
Row = tuple[str, list[tuple[int, Segment]]]
Line = Segment | tuple[str, int, str, str] | list[Segment] | Row


def build_test_pdf(
    pages: list[list[Line]],
    outlines: list[tuple[str, int]] | None = None,
) -> bytes:
    """Build a minimal valid PDF with custom fonts, sizes, pages, and outlines.

    Each page item is `(font_key, font_size, text)` where `font_key` is
    `"F1"` (Helvetica) or `"F2"` (Helvetica-Bold), optionally followed by
    `"tight"` to keep the next line in the same text box, or a list of such
    segments printed on one line. `outlines` is a list of
    `(title, one_based_page)` entries.
    """
    objects: list[bytes] = []

    def add_obj(body: bytes) -> int:
        objects.append(body)
        return len(objects)

    catalog_id = add_obj(b"")
    pages_id = add_obj(b"")
    font1_id = add_obj(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
    font2_id = add_obj(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold >>")

    page_ids: list[int] = []
    for lines in pages:
        stream_parts = ["BT"]
        y = 750
        previous: tuple[int, bool] | None = None  # size and tightness
        for line in lines:
            placed: list[tuple[int, Segment]] | None = None
            if isinstance(line, tuple) and line[0] == "row":
                row = cast(Row, line)
                placed = row[1]
                segments: list[Segment] = [segment for _, segment in row[1]]
            else:
                segments = line if isinstance(line, list) else [line[:3]]  # type: ignore[list-item]
            size = max(segment[1] for segment in segments)
            if previous is not None:
                previous_size, tight = previous
                y -= (
                    previous_size + 2
                    if tight
                    else size + 12
                    if size > previous_size
                    else max(previous_size + 6, 16)
                )
            if placed is not None:
                for x, (font_key, font_size, text) in placed:
                    escaped = _escape_pdf_text(text)
                    stream_parts.append(f"1 0 0 1 {x} {y} Tm")
                    stream_parts.append(f"/{font_key} {font_size} Tf ({escaped}) Tj")
                previous = (size, False)
                continue
            stream_parts.append(f"1 0 0 1 72 {y} Tm")
            for font_key, font_size, text in segments:
                escaped = _escape_pdf_text(text)
                stream_parts.append(f"/{font_key} {font_size} Tf ({escaped}) Tj")
            previous = (size, not isinstance(line, list) and len(line) == 4)
        stream_parts.append("ET")
        stream_bytes = "\n".join(stream_parts).encode("latin-1")
        content_id = add_obj(
            f"<< /Length {len(stream_bytes)} >>\nstream\n".encode("ascii")
            + stream_bytes
            + b"\nendstream"
        )
        page_id = add_obj(
            (
                f"<< /Type /Page /Parent {pages_id} 0 R "
                f"/MediaBox [0 0 612 792] "
                f"/Resources << /Font << /F1 {font1_id} 0 R /F2 {font2_id} 0 R >> >> "
                f"/Contents {content_id} 0 R >>"
            ).encode("ascii")
        )
        page_ids.append(page_id)

    kids = " ".join(f"{pid} 0 R" for pid in page_ids)
    objects[pages_id - 1] = (
        f"<< /Type /Pages /Kids [ {kids} ] /Count {len(page_ids)} >>"
    ).encode("ascii")

    outlines_ref = ""
    if outlines:
        outlines_root_id = add_obj(b"")
        item_ids: list[int] = []
        for _title, _page_num in outlines:
            item_ids.append(add_obj(b""))
        for idx, (title, page_num) in enumerate(outlines):
            target_page_id = page_ids[page_num - 1]
            prev_part = f"/Prev {item_ids[idx - 1]} 0 R " if idx > 0 else ""
            next_part = (
                f"/Next {item_ids[idx + 1]} 0 R " if idx + 1 < len(item_ids) else ""
            )
            escaped_title = _escape_pdf_text(title)
            objects[item_ids[idx] - 1] = (
                f"<< /Title ({escaped_title}) /Parent {outlines_root_id} 0 R "
                f"{prev_part}{next_part}"
                f"/Dest [{target_page_id} 0 R /XYZ null null null] >>"
            ).encode("ascii")
        objects[outlines_root_id - 1] = (
            f"<< /Type /Outlines /First {item_ids[0]} 0 R "
            f"/Last {item_ids[-1]} 0 R /Count {len(item_ids)} >>"
        ).encode("ascii")
        outlines_ref = f" /Outlines {outlines_root_id} 0 R"

    objects[catalog_id - 1] = (
        f"<< /Type /Catalog /Pages {pages_id} 0 R{outlines_ref} >>"
    ).encode("ascii")

    buffer = bytearray(b"%PDF-1.4\n")
    offsets: list[int] = [0]
    for obj_num, body in enumerate(objects, start=1):
        offsets.append(len(buffer))
        buffer.extend(f"{obj_num} 0 obj\n".encode("ascii"))
        buffer.extend(body)
        buffer.extend(b"\nendobj\n")

    xref_offset = len(buffer)
    buffer.extend(f"xref\n0 {len(objects) + 1}\n".encode("ascii"))
    buffer.extend(b"0000000000 65535 f \n")
    for offset in offsets[1:]:
        buffer.extend(f"{offset:010d} 00000 n \n".encode("ascii"))
    buffer.extend(
        (
            f"trailer\n<< /Size {len(objects) + 1} /Root {catalog_id} 0 R >>\n"
            f"startxref\n{xref_offset}\n%%EOF\n"
        ).encode("ascii")
    )
    return bytes(buffer)


def load_with_port(loader: PdfLoader, path: Path) -> ExtractedDocument:
    return loader.load(path)


def body(lines: int, size: int = 11) -> list[Line]:
    """Body text, so that heading styles are as rare as in a real document."""
    sentence = "Dry eye disease affects the tear film and the ocular surface."
    return [("F1", size, sentence) for _ in range(lines)]


def paths(doc: ExtractedDocument) -> list[tuple[str, ...]]:
    return [section.section_path for section in doc.sections]


def test_loader_extracts_heading_hierarchy_and_page_ranges(tmp_path: Path) -> None:
    pdf_path = tmp_path / "structured.pdf"
    pdf_path.write_bytes(
        build_test_pdf(
            pages=[
                [
                    ("F2", 18, "1. Introduction"),
                    ("F1", 11, "Dry eye disease affects the ocular surface."),
                    ("F2", 14, "1.1 Epidemiology"),
                    ("F1", 11, "Prevalence increases with age."),
                    *body(20),
                ],
                [
                    ("F1", 11, "Continued epidemiological findings across cohorts."),
                    ("F2", 14, "1.2 Risk Factors"),
                    ("F1", 11, "Meibomian gland dysfunction is common."),
                    ("F2", 11, "Modifiable factors"),
                    ("F1", 11, "Environmental humidity and screen time."),
                    *body(20),
                ],
            ]
        )
    )

    doc = load_with_port(PdfMinerLoader(), pdf_path)

    assert doc.page_count == 2
    assert doc.has_headings is True
    assert doc.warnings == ()
    assert [(s.section_path, s.page_start, s.page_end) for s in doc.sections] == [
        (("1. Introduction",), 1, 1),
        (("1. Introduction", "1.1 Epidemiology"), 1, 2),
        (("1. Introduction", "1.2 Risk Factors"), 2, 2),
        (("1. Introduction", "1.2 Risk Factors", "Modifiable factors"), 2, 2),
    ]
    assert "Continued epidemiological findings" in doc.sections[1].text


def test_loader_records_where_each_page_starts_in_a_section(tmp_path: Path) -> None:
    """Each page break points at the first line of that page (#204)."""
    pdf_path = tmp_path / "breaks.pdf"
    pdf_path.write_bytes(
        build_test_pdf(
            pages=[
                [
                    ("F2", 18, "1. Introduction"),
                    ("F1", 11, "First page line."),
                    ("F1", 11, "Another first page line."),
                ],
                [("F1", 11, "Second page line.")],
                [("F1", 11, "Third page line.")],
            ]
        )
    )

    section = PdfMinerLoader().load(pdf_path).sections[0]

    assert [page for _, page in section.page_breaks] == [1, 2, 3]
    for offset, page in section.page_breaks:
        expected = {1: "First page", 2: "Second page", 3: "Third page"}[page]
        assert section.text[offset:].startswith(expected)


def test_loader_uses_pdf_outlines_when_present(tmp_path: Path) -> None:
    pdf_path = tmp_path / "outlined.pdf"
    pdf_path.write_bytes(
        build_test_pdf(
            pages=[
                [
                    ("F1", 11, "Diagnosis"),
                    ("F1", 11, "Perform fluorescein staining and TBUT."),
                ],
                [
                    ("F1", 11, "Management"),
                    ("F1", 11, "Start with preservative-free lubricants."),
                ],
            ],
            outlines=[("Diagnosis", 1), ("Management", 2)],
        )
    )

    doc = PdfMinerLoader().load(pdf_path)

    assert doc.has_headings is True
    assert doc.warnings == ()
    assert [(s.section_path, s.page_start, s.page_end) for s in doc.sections] == [
        (("Diagnosis",), 1, 1),
        (("Management",), 2, 2),
    ]


def test_loader_flags_document_without_headings(tmp_path: Path) -> None:
    pdf_path = tmp_path / "flat.pdf"
    pdf_path.write_bytes(
        build_test_pdf(
            pages=[
                [
                    ("F1", 11, "This paragraph has no heading formatting."),
                    ("F1", 11, "Everything uses the same body font and size."),
                ]
            ]
        )
    )

    doc = PdfMinerLoader().load(pdf_path)

    assert doc.page_count == 1
    assert doc.has_headings is False
    assert doc.warnings
    assert "No headings detected" in doc.warnings[0]
    assert len(doc.sections) == 1
    assert doc.sections[0].section_path == ()
    assert doc.sections[0].page_start == 1
    assert doc.sections[0].page_end == 1


def test_loader_raises_for_missing_file(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        PdfMinerLoader().load(tmp_path / "missing.pdf")


def test_loader_extracts_the_same_text_twice(tmp_path: Path) -> None:
    pdf_path = tmp_path / "doc.pdf"
    pdf_path.write_bytes(
        build_test_pdf(
            [
                [("F2", 18, "Introduction"), ("F1", 10, "First paragraph.")],
                [("F2", 18, "Methods"), ("F1", 10, "Second paragraph.")],
            ]
        )
    )
    loader = PdfMinerLoader()

    assert loader.load(pdf_path) == loader.load(pdf_path)


def test_title_is_the_root_and_front_matter_is_not_a_heading(tmp_path: Path) -> None:
    """The journal name and the authors are not headings (#205)."""
    pdf_path = tmp_path / "front.pdf"
    pdf_path.write_bytes(
        build_test_pdf(
            [
                [
                    ("F1", 14, "Contact Lens and Anterior Eye"),
                    ("F1", 9, "journal homepage: www.example.org/clae"),
                    ("F2", 13, "BCLA CLEAR Presbyopia: Evaluation and diagnosis"),
                    ("F1", 11, "Karen Walsh j, Jill Woods f, Fabrizio Zeri k, a"),
                    ("F1", 9, "a School of Optometry, Aston University, UK"),
                    *body(12),
                    ("F2", 11, "1. Overall purpose"),
                    *body(12),
                ]
            ]
        )
    )

    doc = PdfMinerLoader().load(pdf_path)

    title = "BCLA CLEAR Presbyopia: Evaluation and diagnosis"
    assert paths(doc) == [(), (title,), (title, "1. Overall purpose")]
    assert "Contact Lens and Anterior Eye" in doc.sections[0].text
    assert "Karen Walsh j" in doc.sections[1].text


def test_title_split_over_two_lines_is_one_heading(tmp_path: Path) -> None:
    pdf_path = tmp_path / "split.pdf"
    pdf_path.write_bytes(
        build_test_pdf(
            [
                [
                    ("F2", 18, "IMI Prevention of Myopia"),
                    ("F2", 18, "and Its Progression"),
                    ("F1", 12, "Christine F. Wildsoet,1 Ian Morgan2"),
                    *body(20),
                ]
            ]
        )
    )

    doc = PdfMinerLoader().load(pdf_path)

    assert paths(doc) == [("IMI Prevention of Myopia and Its Progression",)]


def test_running_headers_page_numbers_and_letters_are_not_headings(
    tmp_path: Path,
) -> None:
    """Cases of #205: a running header, a page number and a drop capital."""
    header = ("F2", 12, "IMI Pathologic Myopia")
    pdf_path = tmp_path / "running.pdf"
    pdf_path.write_bytes(
        build_test_pdf(
            [
                [header, ("F2", 20, "T"), *body(30)],
                [header, ("F2", 12, "Genetics"), *body(30), ("F2", 12, "138")],
                [header, *body(30)],
            ]
        )
    )

    doc = PdfMinerLoader().load(pdf_path)

    assert paths(doc) == [(), ("Genetics",)]
    assert "IMI Pathologic Myopia" in doc.sections[1].text


def test_paragraphs_and_sentences_in_a_heading_style_are_not_headings(
    tmp_path: Path,
) -> None:
    """A paragraph, a sentence or a caption in bold is still text (#205)."""
    pdf_path = tmp_path / "paragraphs.pdf"
    pdf_path.write_bytes(
        build_test_pdf(
            [
                [
                    ("F2", 11, "Results"),
                    *body(20),
                    (
                        "F2",
                        11,
                        "This report provides an evidence-based review of",
                        "tight",
                    ),
                    (
                        "F2",
                        11,
                        "current strategies to manage dry eye disease and",
                        "tight",
                    ),
                    ("F2", 11, "its many causes in clinical practice."),
                    *body(10),
                    ("F2", 11, "vision [4]."),
                    ("F2", 11, "Table 1"),
                    *body(10),
                ],
                body(40),
                body(40),
            ]
        )
    )

    doc = PdfMinerLoader().load(pdf_path)

    assert paths(doc) == [("Results",)]


def test_run_in_heading_starts_a_section_and_stays_in_the_text(
    tmp_path: Path,
) -> None:
    pdf_path = tmp_path / "run_in.pdf"
    pdf_path.write_bytes(
        build_test_pdf(
            [
                [
                    ("F2", 13, "Genetics"),
                    *body(20),
                    [
                        ("F2", 11, "Genetic or Acquired."),
                        ("F1", 11, " There are two types of myopia in children"),
                    ],
                    ("F1", 11, "with different causes and outcomes.", "tight"),
                    *body(20),
                ]
            ]
        )
    )

    doc = PdfMinerLoader().load(pdf_path)

    assert paths(doc) == [("Genetics",), ("Genetics", "Genetic or Acquired")]
    assert doc.sections[1].text.startswith("Genetic or Acquired. There are")


def test_numbered_items_out_of_sequence_are_not_headings(tmp_path: Path) -> None:
    """List items and references restart the numbering; sections do not."""
    pdf_path = tmp_path / "numbers.pdf"
    pdf_path.write_bytes(
        build_test_pdf(
            [
                [
                    ("F2", 11, "1. Introduction"),
                    *body(15),
                    ("F2", 11, "2. Treatment"),
                    *body(5),
                    ("F2", 11, "1. At-home treatments"),
                    *body(15),
                    ("F2", 11, "3. Conclusions"),
                    *body(5),
                    ("F2", 9, "2. Turnbull PR, Backhouse S. Eye growth in the squid"),
                    *body(5),
                ]
            ]
        )
    )

    doc = PdfMinerLoader().load(pdf_path)

    assert paths(doc) == [("1. Introduction",), ("2. Treatment",), ("3. Conclusions",)]


def test_numbered_run_in_heading_keeps_its_number(tmp_path: Path) -> None:
    pdf_path = tmp_path / "numbered_run_in.pdf"
    pdf_path.write_bytes(
        build_test_pdf(
            [
                [
                    ("F2", 11, "2.2.1. Acuity"),
                    *body(20),
                    [
                        ("F2", 11, "2.2.1.2. Dynamic visual acuity."),
                        ("F1", 11, " Dynamic visual acuity is the ability"),
                    ],
                    ("F1", 11, "to resolve a moving target.", "tight"),
                    *body(20),
                ]
            ]
        )
    )

    doc = PdfMinerLoader().load(pdf_path)

    assert paths(doc) == [
        ("2.2.1. Acuity",),
        ("2.2.1. Acuity", "2.2.1.2. Dynamic visual acuity"),
    ]


def test_table_header_row_is_not_a_heading(tmp_path: Path) -> None:
    pdf_path = tmp_path / "table.pdf"
    pdf_path.write_bytes(
        build_test_pdf(
            [
                [
                    ("F2", 13, "Genetics"),
                    *body(20),
                    ("row", [(72, ("F2", 9, "Term")), (200, ("F2", 9, "Definition"))]),
                    (
                        "row",
                        [
                            (72, ("F1", 9, "Myopia")),
                            (200, ("F1", 9, "A refractive error")),
                        ],
                    ),
                    *body(20),
                ]
            ]
        )
    )

    doc = PdfMinerLoader().load(pdf_path)

    assert paths(doc) == [("Genetics",)]
    assert "Term" in doc.sections[0].text


def test_headings_side_by_side_in_two_columns_stay_apart(tmp_path: Path) -> None:
    pdf_path = tmp_path / "columns.pdf"
    pdf_path.write_bytes(
        build_test_pdf(
            [
                [
                    *body(20),
                    ("row", [(72, ("F2", 11, "Sex")), (330, ("F2", 11, "Ethnicity"))]),
                    *body(20),
                ]
            ]
        )
    )

    doc = PdfMinerLoader().load(pdf_path)

    # "Sex" has no text of its own in reading order, so only "Ethnicity" makes a
    # section; the point is that the two headings are not joined.
    assert paths(doc) == [(), ("Ethnicity",)]


def test_heading_split_into_two_boxes_on_one_line_is_joined(tmp_path: Path) -> None:
    pdf_path = tmp_path / "split_line.pdf"
    pdf_path.write_bytes(
        build_test_pdf(
            [
                [
                    *body(20),
                    ("row", [(72, ("F2", 11, "1.")), (93, ("F2", 11, "Methods"))]),
                    *body(20),
                ]
            ]
        )
    )

    doc = PdfMinerLoader().load(pdf_path)

    assert ("1. Methods",) in paths(doc)


def test_run_in_heading_that_wraps_is_one_heading(tmp_path: Path) -> None:
    pdf_path = tmp_path / "wrapped_run_in.pdf"
    pdf_path.write_bytes(
        build_test_pdf(
            [
                [
                    ("F2", 13, "Pathologic Myopia"),
                    *body(30),
                    ("F2", 11, "The Classification of Myopic Macu-", "tight"),
                    [
                        ("F2", 11, "lopathy."),
                        ("F1", 11, " Recently an international panel proposed"),
                    ],
                    ("F1", 11, "a simplified system for its grading.", "tight"),
                    *body(30),
                ]
            ]
        )
    )

    doc = PdfMinerLoader().load(pdf_path)

    assert paths(doc)[1] == (
        "Pathologic Myopia",
        "The Classification of Myopic Maculopathy",
    )
    assert doc.sections[1].text.startswith("The Classification of Myopic Macu-")
    assert "lopathy. Recently" in doc.sections[1].text
