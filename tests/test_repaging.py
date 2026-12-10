"""Correct the pages of chunks already loaded (#204)."""

import io
from collections.abc import Mapping, Sequence
from pathlib import Path

from test_admission import make_source

from easyoptics.application.ingestion import IngestCorpusUseCase
from easyoptics.application.repaging import RepageCorpusUseCase, RepageStatus
from easyoptics.domain.admission import AdmittedSource, DirectoryAdmissionReport
from easyoptics.domain.chunking import ChunkingConfig
from easyoptics.domain.documents import ExtractedDocument, ExtractedSection
from easyoptics.domain.ingestion import StoredChunkPages
from easyoptics.domain.manifest import SourceManifest
from easyoptics.infrastructure.chunker import SectionChunker
from easyoptics.presentation.cli import execute_cli

DOCUMENT = ExtractedDocument(
    source_path="a.pdf",
    page_count=2,
    sections=(
        ExtractedSection(
            section_path=("1. Intro",),
            page_start=1,
            page_end=2,
            text="Page one text.\nPage two text.",
            page_breaks=((0, 1), (len("Page one text.\n"), 2)),
        ),
    ),
    has_headings=True,
)
CHUNKER = SectionChunker(ChunkingConfig(max_chars=20, overlap_chars=0))


class FakeLoader:
    def load(self, path: Path) -> ExtractedDocument:
        return DOCUMENT


class FakeRepository:
    def __init__(self, stored: dict[str, list[StoredChunkPages]]) -> None:
        self.stored = stored
        self.updates: list[tuple[int, dict[str, tuple[int, int]]]] = []

    def find_document_version_id(self, source_id: str, sha256: str) -> int | None:
        return 7 if source_id in self.stored else None

    def stored_chunk_pages(self, version_id: int) -> Sequence[StoredChunkPages]:
        return next(iter(self.stored.values()))

    def update_chunk_pages(
        self, version_id: int, pages: Mapping[str, tuple[int, int]]
    ) -> None:
        self.updates.append((version_id, dict(pages)))


def _stored(source_id: str, pages: tuple[int, int] | None) -> list[StoredChunkPages]:
    """Chunks as stored: with `pages`, the old whole-section range."""
    return [
        StoredChunkPages(
            c.stable_id,
            c.content_hash,
            *(pages or (c.page_start, c.page_end)),
        )
        for c in CHUNKER.chunk(source_id, DOCUMENT)
    ]


def _use_case(repo: FakeRepository, source_id: str) -> RepageCorpusUseCase:
    admitted = (
        AdmittedSource(Path(f"{source_id}.pdf"), make_source(source_id, b"pdf"), "sha"),
    )
    return RepageCorpusUseCase(
        manifest_loader=lambda path: SourceManifest(sources=()),
        admission_checker=lambda data_dir, manifest: DirectoryAdmissionReport(
            admitted=admitted, rejected=()
        ),
        pdf_loader=FakeLoader(),
        chunker=CHUNKER,
        repository=repo,
    )


def _run(repo: FakeRepository, source_id: str = "doc-a") -> RepageStatus:
    result = _use_case(repo, source_id).execute(
        data_dir=Path("data"), manifest_path=Path("m.yaml")
    )
    return result.outcomes[0].status


def test_updates_the_pages_of_each_chunk() -> None:
    stored = _stored("doc-a", (1, 2))
    repo = FakeRepository({"doc-a": stored})

    assert _run(repo) is RepageStatus.UPDATED
    assert repo.updates == [
        (7, {stored[0].stable_id: (1, 1), stored[1].stable_id: (2, 2)})
    ]


def test_is_idempotent() -> None:
    repo = FakeRepository({"doc-a": _stored("doc-a", None)})

    assert _run(repo) is RepageStatus.UNCHANGED
    assert repo.updates == []


def test_changed_text_leaves_the_version_untouched() -> None:
    stored = _stored("doc-a", (1, 2))
    stored[1] = StoredChunkPages(stored[1].stable_id, "other-hash", 1, 2)
    repo = FakeRepository({"doc-a": stored})

    assert _run(repo) is RepageStatus.MISMATCH
    assert repo.updates == []


def test_different_chunk_ids_leave_the_version_untouched() -> None:
    repo = FakeRepository({"doc-a": _stored("doc-a", (1, 2))[:1]})

    assert _run(repo) is RepageStatus.MISMATCH
    assert repo.updates == []


def test_source_not_ingested_is_reported() -> None:
    repo = FakeRepository({})

    assert _run(repo, "doc-b") is RepageStatus.NOT_INGESTED


def _no_ingest() -> IngestCorpusUseCase:
    raise AssertionError("ingest must not run")


def test_cli_reports_and_fails_on_mismatch() -> None:
    stored = _stored("doc-a", (1, 2))
    good = _use_case(FakeRepository({"doc-a": stored}), "doc-a")
    out = io.StringIO()

    code = execute_cli(
        ["repage"], ingest_use_case=_no_ingest, repage_use_case=good, stdout=out
    )

    assert code == 0
    assert "[updated] doc-a (version=7, chunks=2, pages_changed=2)" in out.getvalue()
    assert "Summary: versions=1, pages_changed=2, mismatches=0" in out.getvalue()

    stored[0] = StoredChunkPages(stored[0].stable_id, "other-hash", 1, 2)
    bad = _use_case(FakeRepository({"doc-a": stored}), "doc-a")
    code = execute_cli(
        ["repage"], ingest_use_case=_no_ingest, repage_use_case=bad, stdout=out
    )

    assert code == 1
