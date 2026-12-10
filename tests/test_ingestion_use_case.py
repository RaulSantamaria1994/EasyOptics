import hashlib
import io
from collections.abc import Sequence
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
import yaml

from easyoptics.application.ingestion import IngestCorpusUseCase
from easyoptics.bootstrap import load_ingest_database_url
from easyoptics.domain.chunking import TextChunk
from easyoptics.domain.chunking import content_sha256 as content_digest
from easyoptics.domain.documents import ExtractedDocument
from easyoptics.domain.manifest import ManifestSource
from easyoptics.infrastructure.admission import check_directory_admission
from easyoptics.infrastructure.chunker import SectionChunker
from easyoptics.infrastructure.corpus_repository import ts_config_for_language
from easyoptics.infrastructure.manifest import load_source_manifest
from easyoptics.infrastructure.pdf_loader import PdfMinerLoader
from easyoptics.presentation.cli import execute_cli


def _simple_pdf(lines: list[tuple[str, int, str]]) -> bytes:
    """Build a minimal 1-page PDF with Helvetica (`F1`) or Bold (`F2`)."""
    stream_parts = ["BT"]
    y = 750
    for font_key, size, text in lines:
        escaped = text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
        stream_parts.append(f"/{font_key} {size} Tf 1 0 0 1 72 {y} Tm ({escaped}) Tj")
        y -= max(size + 6, 16)
    stream_parts.append("ET")
    stream_bytes = "\n".join(stream_parts).encode("latin-1")

    objs = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [ 5 0 R ] /Count 1 >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
        b"/Resources << /Font << /F1 3 0 R /F2 4 0 R >> >> /Contents 6 0 R >>",
        f"<< /Length {len(stream_bytes)} >>\nstream\n".encode("ascii")
        + stream_bytes
        + b"\nendstream",
    ]
    buf = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for idx, body in enumerate(objs, start=1):
        offsets.append(len(buf))
        buf.extend(f"{idx} 0 obj\n".encode("ascii") + body + b"\nendobj\n")
    xref = len(buf)
    buf.extend(f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode("ascii"))
    for off in offsets[1:]:
        buf.extend(f"{off:010d} 00000 n \n".encode("ascii"))
    buf.extend(
        (
            f"trailer\n<< /Size {len(objs) + 1} /Root 1 0 R >>\n"
            f"startxref\n{xref}\n%%EOF\n"
        ).encode("ascii")
    )
    return bytes(buf)


class FakeCorpusRepository:
    def __init__(self) -> None:
        self.versions: list[tuple[int, str, str, tuple[TextChunk, ...]]] = []

    def find_document_version_id(
        self, source_id: str, sha256: str, content_sha256: str
    ) -> int | None:
        for version_id, src_id, version_sha, chunks in self.versions:
            if (
                src_id == source_id
                and version_sha == sha256
                and content_digest(chunks) == content_sha256
            ):
                return version_id
        return None

    def ingest_document_version(
        self,
        source: ManifestSource,
        sha256: str,
        chunks: Sequence[TextChunk],
    ) -> int:
        version_id = len(self.versions) + 1
        self.versions.append((version_id, source.id, sha256, tuple(chunks)))
        return version_id


def _manifest_entry(
    source_id: str,
    payload: bytes,
    *,
    kind: str = "guideline",
    language: str = "en",
) -> dict[str, Any]:
    entry: dict[str, Any] = {
        "id": source_id,
        "kind": kind,
        "title": f"Title {source_id}",
        "holder": "Example",
        "url": "https://example.org/doc.pdf",
        "license": "CC-BY-4.0",
        "license_url": "https://creativecommons.org/licenses/by/4.0/",
        "license_checked_at": "2026-12-03",
        "tdm_reservation": "none",
        "tdm_checked_at": "2026-12-03",
        "non_commercial": False,
        "language": language,
        "sha256": hashlib.sha256(payload).hexdigest(),
        "downloaded_at": "2026-12-07",
    }
    if kind == "catalog":
        entry["market"] = "ES"
        entry["valid_from"] = "2026-01-01"
    return entry


def _write_manifest(path: Path, entries: list[dict[str, Any]]) -> None:
    path.write_text(
        yaml.safe_dump({"sources": entries}, sort_keys=False),
        encoding="utf-8",
    )


def _make_use_case(repo: FakeCorpusRepository) -> IngestCorpusUseCase:
    return IngestCorpusUseCase(
        manifest_loader=load_source_manifest,
        admission_checker=check_directory_admission,
        pdf_loader=PdfMinerLoader(),
        chunker=SectionChunker(),
        repository=repo,
    )


def test_ingestion_is_idempotent_and_creates_new_version_on_change(
    tmp_path: Path,
) -> None:
    data_dir = tmp_path / "data"
    data_dir.mkdir()
    manifest_path = data_dir / "sources.manifest.yaml"

    pdf_v1 = _simple_pdf(
        [("F2", 18, "1. Intro"), ("F1", 11, "Initial guideline evidence.")]
    )
    unchanged_pdf = _simple_pdf(
        [("F2", 18, "1. Scope"), ("F1", 11, "Stable second source.")]
    )
    (data_dir / "doc-a.pdf").write_bytes(pdf_v1)
    (data_dir / "doc-b.pdf").write_bytes(unchanged_pdf)
    _write_manifest(
        manifest_path,
        [_manifest_entry("doc-a", pdf_v1), _manifest_entry("doc-b", unchanged_pdf)],
    )

    repo = FakeCorpusRepository()
    use_case = _make_use_case(repo)

    first = use_case.execute(data_dir=data_dir, manifest_path=manifest_path)
    assert first.ingested_count == 2
    assert first.skipped_count == 0
    assert len(repo.versions) == 2

    second = use_case.execute(data_dir=data_dir, manifest_path=manifest_path)
    assert second.ingested_count == 0
    assert second.skipped_count == 2
    assert len(repo.versions) == 2

    # Update only doc-a; doc-b remains skipped and doc-a creates version 3.
    pdf_v2 = _simple_pdf(
        [("F2", 18, "1. Intro"), ("F1", 11, "Updated guideline evidence.")]
    )
    (data_dir / "doc-a.pdf").write_bytes(pdf_v2)
    _write_manifest(
        manifest_path,
        [_manifest_entry("doc-a", pdf_v2), _manifest_entry("doc-b", unchanged_pdf)],
    )

    third = use_case.execute(data_dir=data_dir, manifest_path=manifest_path)
    assert third.ingested_count == 1
    assert third.skipped_count == 1
    assert len(repo.versions) == 3
    assert [v[0] for v in repo.versions if v[1] == "doc-a"] == [1, 3]


class _SuffixChunker:
    """Chunk like `SectionChunker`, appending `suffix` to every chunk's text."""

    def __init__(self, suffix: str) -> None:
        self.suffix = suffix

    def chunk(
        self, source_id: str, document: ExtractedDocument
    ) -> tuple[TextChunk, ...]:
        return tuple(
            replace(
                chunk, content=chunk.content + self.suffix, content_hash=self.suffix
            )
            for chunk in SectionChunker().chunk(source_id, document)
        )


def test_same_pdf_with_new_text_creates_a_new_version(tmp_path: Path) -> None:
    data_dir = tmp_path / "data"
    data_dir.mkdir()
    manifest_path = data_dir / "sources.manifest.yaml"
    pdf = _simple_pdf([("F2", 18, "1. Intro"), ("F1", 11, "Guideline evidence.")])
    (data_dir / "doc-a.pdf").write_bytes(pdf)
    _write_manifest(manifest_path, [_manifest_entry("doc-a", pdf)])
    repo = FakeCorpusRepository()
    chunker = _SuffixChunker("old")
    use_case = IngestCorpusUseCase(
        manifest_loader=load_source_manifest,
        admission_checker=check_directory_admission,
        pdf_loader=PdfMinerLoader(),
        chunker=chunker,
        repository=repo,
    )

    use_case.execute(data_dir=data_dir, manifest_path=manifest_path)
    same_text = use_case.execute(data_dir=data_dir, manifest_path=manifest_path)
    chunker.suffix = "new"
    new_text = use_case.execute(data_dir=data_dir, manifest_path=manifest_path)

    assert same_text.skipped_count == 1
    assert new_text.ingested_count == 1
    assert [(v[0], v[2]) for v in repo.versions] == [
        (1, hashlib.sha256(pdf).hexdigest()),
        (2, hashlib.sha256(pdf).hexdigest()),
    ]


def test_cli_reports_missing_headings_skips_catalog_and_fails_on_rejection(
    tmp_path: Path,
) -> None:
    data_dir = tmp_path / "data"
    data_dir.mkdir()
    manifest_path = data_dir / "sources.manifest.yaml"

    flat_pdf = _simple_pdf([("F1", 11, "Plain body text without any headings.")])
    catalog_bytes = b"catalog placeholder"
    (data_dir / "flat-doc.pdf").write_bytes(flat_pdf)
    (data_dir / "rogue.pdf").write_bytes(b"not in manifest")
    _write_manifest(
        manifest_path,
        [
            _manifest_entry("flat-doc", flat_pdf),
            _manifest_entry("cat-es", catalog_bytes, kind="catalog"),
        ],
    )

    repo = FakeCorpusRepository()
    stdout = io.StringIO()
    stderr = io.StringIO()

    code = execute_cli(
        [
            "ingest",
            "--data-dir",
            str(data_dir),
            "--manifest",
            str(manifest_path),
        ],
        ingest_use_case=_make_use_case(repo),
        stdout=stdout,
        stderr=stderr,
    )

    assert code == 1
    assert len(repo.versions) == 1
    assert "[ingested] flat-doc" in stdout.getvalue()
    assert "WARNING [flat-doc]: No headings detected" in stderr.getvalue()
    assert "REJECTED [not_in_manifest] rogue" in stderr.getvalue()


def test_cli_succeeds_on_clean_run_and_handles_invalid_manifest(
    tmp_path: Path,
) -> None:
    data_dir = tmp_path / "data"
    data_dir.mkdir()
    manifest_path = data_dir / "sources.manifest.yaml"
    manifest_path.write_text("sources: []\n", encoding="utf-8")

    repo = FakeCorpusRepository()
    stdout = io.StringIO()
    stderr = io.StringIO()
    code = execute_cli(
        ["ingest", "--data-dir", str(data_dir), "--manifest", str(manifest_path)],
        ingest_use_case=_make_use_case(repo),
        stdout=stdout,
        stderr=stderr,
    )
    assert code == 0
    assert "Summary: ingested=0, skipped=0, rejected=0" in stdout.getvalue()

    manifest_path.write_text("invalid: []\n", encoding="utf-8")
    err_out = io.StringIO()
    bad_code = execute_cli(
        ["ingest", "--data-dir", str(data_dir), "--manifest", str(manifest_path)],
        ingest_use_case=_make_use_case(repo),
        stdout=io.StringIO(),
        stderr=err_out,
    )
    assert bad_code == 1
    assert "ERROR:" in err_out.getvalue()


def test_load_ingest_database_url_uses_ingest_role_and_requires_vars() -> None:
    url = load_ingest_database_url(
        {
            "DATABASE_URL": "postgresql+psycopg://owner:ownerpass@127.0.0.1:5432/eo",
            "EASYOPTICS_INGEST_DB_PASSWORD": "ingest-secret",
        }
    )
    assert url.username == "easyoptics_ingest"
    assert url.password == "ingest-secret"
    assert url.database == "eo"

    with pytest.raises(SystemExit, match="DATABASE_URL"):
        load_ingest_database_url({"EASYOPTICS_INGEST_DB_PASSWORD": "x"})
    with pytest.raises(SystemExit, match="EASYOPTICS_INGEST_DB_PASSWORD"):
        load_ingest_database_url(
            {"DATABASE_URL": "postgresql+psycopg://owner:pass@127.0.0.1:5432/eo"}
        )


@pytest.mark.parametrize(
    ("lang", "expected"),
    [("en", "english"), ("es", "spanish"), ("ES", "spanish"), ("ja", "simple")],
)
def test_ts_config_for_language(lang: str, expected: str) -> None:
    assert ts_config_for_language(lang) == expected
