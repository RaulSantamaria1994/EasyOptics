from pathlib import Path

import pytest

from easyoptics.domain.documents import ExtractedDocument, PdfLoader
from easyoptics.infrastructure.pdf_loader import PdfMinerLoader


def _escape_pdf_text(text: str) -> str:
    return text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def build_test_pdf(
    pages: list[list[tuple[str, int, str]]],
    outlines: list[tuple[str, int]] | None = None,
) -> bytes:
    """Build a minimal valid PDF with custom fonts, sizes, pages, and outlines.

    Each page item is `(font_key, font_size, text)` where `font_key` is
    `"F1"` (Helvetica) or `"F2"` (Helvetica-Bold). `outlines` is a list of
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
        for font_key, size, text in lines:
            escaped = _escape_pdf_text(text)
            stream_parts.append(
                f"/{font_key} {size} Tf 1 0 0 1 72 {y} Tm ({escaped}) Tj"
            )
            y -= max(size + 6, 16)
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
                ],
                [
                    ("F1", 11, "Continued epidemiological findings across cohorts."),
                    ("F2", 14, "1.2 Risk Factors"),
                    ("F1", 11, "Meibomian gland dysfunction is common."),
                    ("F2", 11, "Modifiable factors"),
                    ("F1", 11, "Environmental humidity and screen time."),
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
