import hashlib

import pytest

from easyoptics.domain.chunking import (
    PROVISIONAL_MAX_CHARS,
    PROVISIONAL_OVERLAP_CHARS,
    ChunkingConfig,
    DocumentChunker,
    TableHandling,
    TextChunk,
    content_sha256,
)
from easyoptics.domain.documents import (
    ExtractedDocument,
    ExtractedSection,
    ExtractedTable,
)
from easyoptics.infrastructure.chunker import SectionChunker


def chunk_with_port(
    chunker: DocumentChunker, source_id: str, doc: ExtractedDocument
) -> tuple[TextChunk, ...]:
    return chunker.chunk(source_id, doc)


def make_doc(*sections: ExtractedSection) -> ExtractedDocument:
    return ExtractedDocument(
        source_path="sample.pdf",
        page_count=max((s.page_end for s in sections), default=0),
        sections=sections,
        has_headings=any(bool(s.section_path) for s in sections),
    )


def test_provisional_config_defaults_and_validation() -> None:
    default_cfg = ChunkingConfig()
    assert default_cfg.max_chars == PROVISIONAL_MAX_CHARS == 1500
    assert default_cfg.overlap_chars == PROVISIONAL_OVERLAP_CHARS == 200
    assert default_cfg.table_handling is TableHandling.KEEP_INTACT

    with pytest.raises(ValueError, match="max_chars"):
        ChunkingConfig(max_chars=0)
    with pytest.raises(ValueError, match="overlap_chars"):
        ChunkingConfig(overlap_chars=-1)
    with pytest.raises(ValueError, match="overlap_chars"):
        ChunkingConfig(max_chars=100, overlap_chars=100)


def test_short_sections_keep_boundaries_pages_and_hashes() -> None:
    doc = make_doc(
        ExtractedSection(
            section_path=("1. Introduction",),
            page_start=1,
            page_end=1,
            text="Dry eye disease is multifactorial.",
        ),
        ExtractedSection(
            section_path=("2. Diagnosis", "2.1 Osmolarity"),
            page_start=2,
            page_end=3,
            text="Tear osmolarity should be measured before invasive tests.",
        ),
    )

    chunks = chunk_with_port(SectionChunker(), "tfos-dews-iii", doc)

    assert len(chunks) == 2
    assert chunks[0].chunk_index == 0
    assert chunks[0].section_path == ("1. Introduction",)
    assert chunks[0].page_start == 1
    assert chunks[0].page_end == 1
    assert chunks[0].content == "Dry eye disease is multifactorial."
    assert (
        chunks[0].content_hash
        == hashlib.sha256(chunks[0].content.encode("utf-8")).hexdigest()
    )

    assert chunks[1].chunk_index == 1
    assert chunks[1].section_path == ("2. Diagnosis", "2.1 Osmolarity")
    assert chunks[1].page_start == 2
    assert chunks[1].page_end == 3
    assert chunks[0].stable_id.startswith("tfos-dews-iii:")
    assert chunks[0].stable_id != chunks[1].stable_id


def test_long_section_splits_with_overlap_without_crossing_sections() -> None:
    sentences = [
        f"Sentence {i}: clinical guidance on tear film stability." for i in range(12)
    ]
    long_text = " ".join(sentences)
    doc = make_doc(
        ExtractedSection(
            section_path=("1. Therapy",),
            page_start=4,
            page_end=5,
            text=long_text,
        ),
        ExtractedSection(
            section_path=("2. Follow-up",),
            page_start=6,
            page_end=6,
            text="Re-evaluate symptoms after four weeks.",
        ),
    )

    chunker = SectionChunker(ChunkingConfig(max_chars=180, overlap_chars=40))
    chunks = chunker.chunk("dews-therapy", doc)

    therapy_chunks = [c for c in chunks if c.section_path == ("1. Therapy",)]
    followup_chunks = [c for c in chunks if c.section_path == ("2. Follow-up",)]

    assert len(therapy_chunks) >= 3
    assert all(len(c.content) <= 180 for c in therapy_chunks)
    assert all((c.page_start, c.page_end) == (4, 5) for c in therapy_chunks)
    assert len(followup_chunks) == 1
    assert followup_chunks[0].content == "Re-evaluate symptoms after four weeks."
    assert "Sentence" not in followup_chunks[0].content

    # Consecutive chunks inside the long section share overlapping text.
    first_tail_words = set(therapy_chunks[0].content.split()[-4:])
    second_head_words = set(therapy_chunks[1].content.split()[:8])
    assert first_tail_words & second_head_words


def test_stable_id_is_deterministic_and_isolated_by_section() -> None:
    intro_short = ExtractedSection(("1. Intro",), 1, 1, "Short intro.")
    intro_long = ExtractedSection(
        ("1. Intro",),
        1,
        1,
        " ".join(f"Paragraph {i} with extra diagnostic detail." for i in range(10)),
    )
    unchanged = ExtractedSection(("2. Methods",), 2, 2, "Standard protocol.")

    chunker = SectionChunker(ChunkingConfig(max_chars=120, overlap_chars=20))
    chunks_v1 = chunker.chunk("src-1", make_doc(intro_short, unchanged))
    chunks_v2 = chunker.chunk("src-1", make_doc(intro_long, unchanged))

    assert chunks_v1[-1].stable_id == chunks_v2[-1].stable_id
    assert chunks_v1[-1].content_hash == chunks_v2[-1].content_hash


def test_duplicate_section_paths_produce_unique_stable_ids() -> None:
    doc = make_doc(
        ExtractedSection(("Notes",), 1, 1, "First note."),
        ExtractedSection(("Notes",), 2, 2, "Second note."),
    )

    chunks = SectionChunker().chunk("src-dup", doc)

    assert len(chunks) == 2
    assert len({c.stable_id for c in chunks}) == 2


def test_table_handling_modes() -> None:
    small_table = ExtractedTable(
        page=3,
        rows=(("Test", "Cutoff"), ("TBUT", "< 10 s"), ("Osmolarity", ">= 308 mOsm/L")),
    )
    large_table = ExtractedTable(
        page=4,
        rows=(("Parameter", "Clinical Threshold Value"),)
        + tuple((f"Metric {i}", f"Threshold value {i} units") for i in range(8)),
    )
    section = ExtractedSection(
        section_path=("3. Criteria",),
        page_start=3,
        page_end=4,
        text="Diagnostic cutoffs are summarized below.",
        tables=(small_table, large_table),
    )
    doc = make_doc(section)

    keep_chunks = SectionChunker(
        ChunkingConfig(
            max_chars=160, overlap_chars=20, table_handling=TableHandling.KEEP_INTACT
        )
    ).chunk("src-t", doc)
    assert len(keep_chunks) == 2
    assert "| Test | Cutoff |" in keep_chunks[0].content
    assert "| Metric 7 | Threshold value 7 units |" in keep_chunks[1].content
    assert keep_chunks[1].page_start == 4
    assert keep_chunks[1].page_end == 4

    separate_chunks = SectionChunker(
        ChunkingConfig(
            max_chars=500, overlap_chars=50, table_handling=TableHandling.SEPARATE
        )
    ).chunk("src-t", doc)
    assert len(separate_chunks) == 3
    assert separate_chunks[0].content == "Diagnostic cutoffs are summarized below."
    assert "| TBUT | < 10 s |" in separate_chunks[1].content
    assert "| Metric 0 | Threshold value 0 units |" in separate_chunks[2].content

    excluded_chunks = SectionChunker(
        ChunkingConfig(
            max_chars=500, overlap_chars=50, table_handling=TableHandling.EXCLUDE
        )
    ).chunk("src-t", doc)
    assert len(excluded_chunks) == 1
    assert "TBUT" not in excluded_chunks[0].content


def test_empty_document_and_invalid_source_id() -> None:
    chunker = SectionChunker()
    assert chunker.chunk("src-empty", make_doc()) == ()
    with pytest.raises(ValueError, match="source_id"):
        chunker.chunk("   ", make_doc())


# --- Pages of each fragment (#204) --------------------------------------------


def _paged_section() -> ExtractedSection:
    """A section over pages 3-5 whose text marks the page of each sentence."""
    pages = {3: 8, 4: 8, 5: 8}
    lines: list[str] = []
    breaks: list[tuple[int, int]] = []
    offset = 0
    for page, count in pages.items():
        breaks.append((offset, page))
        for i in range(count):
            line = f"Page{page} sentence {i}: tear film guidance text."
            lines.append(line)
            offset += len(line) + 1
    return ExtractedSection(
        section_path=("1. Therapy",),
        page_start=3,
        page_end=5,
        text="\n".join(lines),
        page_breaks=tuple(breaks),
    )


def test_fragments_get_the_pages_of_their_own_text() -> None:
    config = ChunkingConfig(max_chars=180, overlap_chars=40)
    chunks = SectionChunker(config).chunk("dews", make_doc(_paged_section()))

    assert len(chunks) > 3
    for chunk in chunks:
        pages = {int(word[4:]) for word in chunk.content.split() if word[:4] == "Page"}
        # Pages named in the text, plus a page whose sentence was cut at the start.
        assert chunk.page_start <= min(pages)
        assert chunk.page_end == max(pages)
        assert chunk.page_start >= min(pages) - 1
    assert any(c.page_start == c.page_end for c in chunks)
    assert any(c.page_start < c.page_end for c in chunks)


def test_pages_do_not_change_text_or_ids() -> None:
    section = _paged_section()
    unpaged = ExtractedSection(
        section_path=section.section_path,
        page_start=section.page_start,
        page_end=section.page_end,
        text=section.text,
    )
    config = ChunkingConfig(max_chars=180, overlap_chars=40)

    paged = SectionChunker(config).chunk("dews", make_doc(section))
    before = SectionChunker(config).chunk("dews", make_doc(unpaged))

    assert [(c.stable_id, c.content, c.content_hash) for c in paged] == [
        (c.stable_id, c.content, c.content_hash) for c in before
    ]
    assert all((c.page_start, c.page_end) == (3, 5) for c in before)


def test_leading_spaces_do_not_shift_pages() -> None:
    section = ExtractedSection(
        section_path=("1. Therapy",),
        page_start=1,
        page_end=2,
        text="   first page text\nsecond page text",
        page_breaks=((0, 1), (len("   first page text\n"), 2)),
    )
    config = ChunkingConfig(max_chars=20, overlap_chars=0)

    chunks = SectionChunker(config).chunk("doc", make_doc(section))

    assert [(c.content, c.page_start, c.page_end) for c in chunks] == [
        ("first page text", 1, 1),
        ("second page text", 2, 2),
    ]


def test_table_widens_the_pages_of_the_fragment_it_joins() -> None:
    section = ExtractedSection(
        section_path=("2. Tables",),
        page_start=1,
        page_end=3,
        text="Short text on page one.",
        tables=(ExtractedTable(page=3, rows=(("a", "b"), ("1", "2"))),),
        page_breaks=((0, 1),),
    )

    chunks = SectionChunker().chunk("doc", make_doc(section))

    assert [(c.page_start, c.page_end) for c in chunks] == [(1, 3)]


def test_content_sha256_depends_on_text_sections_and_order() -> None:
    def chunk(
        index: int, content_hash: str, path: tuple[str, ...] = ("Intro",)
    ) -> TextChunk:
        return TextChunk(
            stable_id=f"doc:{index}",
            chunk_index=index,
            section_path=path,
            page_start=1,
            page_end=1,
            content="text",
            content_hash=content_hash,
        )

    first = [chunk(0, "aa"), chunk(1, "bb")]
    shuffled = [chunk(1, "bb"), chunk(0, "aa")]
    changed = [chunk(0, "aa"), chunk(1, "cc")]
    moved = [chunk(0, "aa"), chunk(1, "bb", ("Intro", "Methods"))]

    assert content_sha256(first) == content_sha256(shuffled)
    assert content_sha256(first) != content_sha256(changed)
    assert content_sha256(first) != content_sha256(moved)  # #205
    assert content_sha256(moved) == (
        hashlib.sha256(b"aa\tIntro\nbb\tIntro\x1fMethods").hexdigest()
    )
