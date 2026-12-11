import hashlib
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import pytest
import yaml
from fakes import FakeEmbeddingModel

from easyoptics.application.embeddings import EmbedDocumentVersionUseCase
from easyoptics.application.ingestion import IngestCorpusUseCase
from easyoptics.domain.chunking import TextChunk
from easyoptics.domain.chunking import content_sha256 as content_digest
from easyoptics.domain.embeddings import (
    ChunkForEmbedding,
    EmbeddingModelInfo,
    EmbeddingModelStatus,
    GeneratedChunkEmbedding,
)
from easyoptics.domain.manifest import ManifestSource
from easyoptics.infrastructure.admission import check_directory_admission
from easyoptics.infrastructure.chunker import SectionChunker
from easyoptics.infrastructure.embedding_repository import format_pgvector
from easyoptics.infrastructure.manifest import load_source_manifest
from easyoptics.infrastructure.pdf_loader import PdfMinerLoader


def _simple_pdf(lines: list[tuple[str, int, str]]) -> bytes:
    stream_parts = ["BT"]
    y = 750
    for font_key, size, text_line in lines:
        escaped = (
            text_line.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
        )
        stream_parts.append(f"/{font_key} {size} Tf 1 0 0 1 72 {y} Tm ({escaped}) Tj")
        y -= max(size + 6, 16) + 12  # a heading is not glued to the text above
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


class FakeCorpusAndEmbeddingStore:
    def __init__(self) -> None:
        self.versions: dict[int, tuple[str, str, str]] = {}
        self.chunks: dict[int, tuple[int, str, str, str]] = {}
        self.models: dict[tuple[str, str, str], tuple[int, int]] = {}
        self.embeddings: dict[tuple[int, int], tuple[tuple[float, ...], str]] = {}

    def find_document_version_id(
        self, source_id: str, sha256: str, content_sha256: str
    ) -> int | None:
        for version_id, (src_id, version_sha, digest) in self.versions.items():
            if (
                src_id == source_id
                and version_sha == sha256
                and digest == content_sha256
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
        self.versions[version_id] = (source.id, sha256, content_digest(chunks))
        for chunk in chunks:
            chunk_id = len(self.chunks) + 1
            self.chunks[chunk_id] = (
                version_id,
                source.id,
                chunk.content,
                chunk.content_hash,
            )
        return version_id

    def ensure_model(
        self,
        info: EmbeddingModelInfo,
        *,
        status: EmbeddingModelStatus = EmbeddingModelStatus.BUILDING,
    ) -> int:
        _ = status
        key = (info.provider, info.name, info.version)
        if key in self.models:
            model_id, dims = self.models[key]
            if dims != info.dimensions:
                raise ValueError("Registered model dimension mismatch")
            return model_id
        model_id = len(self.models) + 1
        self.models[key] = (model_id, info.dimensions)
        return model_id

    def copy_reusable_embeddings(
        self,
        source_id: str,
        document_version_id: int,
        model_id: int,
    ) -> int:
        reusable_by_hash: dict[str, tuple[float, ...]] = {}
        for prev_chunk_id, (
            prev_ver,
            prev_src,
            _content,
            c_hash,
        ) in self.chunks.items():
            if prev_src == source_id and prev_ver != document_version_id:
                existing = self.embeddings.get((prev_chunk_id, model_id))
                if existing is not None and existing[1] == c_hash:
                    reusable_by_hash[c_hash] = existing[0]

        reused = 0
        for chunk_id, (ver_id, _src, _content, c_hash) in self.chunks.items():
            if ver_id != document_version_id:
                continue
            if (chunk_id, model_id) in self.embeddings:
                continue
            if c_hash in reusable_by_hash:
                self.embeddings[(chunk_id, model_id)] = (
                    reusable_by_hash[c_hash],
                    c_hash,
                )
                reused += 1
        return reused

    def list_chunks_needing_embeddings(
        self,
        document_version_id: int,
        model_id: int,
    ) -> tuple[ChunkForEmbedding, ...]:
        needed: list[ChunkForEmbedding] = []
        for chunk_id, (ver_id, _src, content, c_hash) in self.chunks.items():
            if ver_id != document_version_id:
                continue
            existing = self.embeddings.get((chunk_id, model_id))
            if existing is None or existing[1] != c_hash:
                needed.append(
                    ChunkForEmbedding(
                        chunk_id=chunk_id,
                        content=content,
                        content_hash=c_hash,
                    )
                )
        return tuple(needed)

    def save_chunk_embeddings(
        self,
        model_id: int,
        items: Sequence[GeneratedChunkEmbedding],
    ) -> int:
        for item in items:
            self.embeddings[(item.chunk_id, model_id)] = (
                item.embedding,
                item.content_hash,
            )
        return len(items)


def _write_manifest(path: Path, source_id: str, payload: bytes) -> None:
    entry: dict[str, Any] = {
        "id": source_id,
        "kind": "guideline",
        "title": "Guideline",
        "holder": "Society",
        "url": "https://example.org/doc.pdf",
        "license": "CC-BY-4.0",
        "license_url": "https://creativecommons.org/licenses/by/4.0/",
        "license_checked_at": "2026-12-03",
        "tdm_reservation": "none",
        "tdm_checked_at": "2026-12-03",
        "non_commercial": False,
        "language": "en",
        "sha256": hashlib.sha256(payload).hexdigest(),
        "downloaded_at": "2026-12-07",
    }
    path.write_text(
        yaml.safe_dump({"sources": [entry]}, sort_keys=False),
        encoding="utf-8",
    )


def test_selective_embedding_generation_and_reuse_across_versions(
    tmp_path: Path,
) -> None:
    data_dir = tmp_path / "data"
    data_dir.mkdir()
    manifest_path = data_dir / "sources.manifest.yaml"

    pdf_v1 = _simple_pdf(
        [
            ("F2", 18, "1. Scope"),
            ("F1", 11, "Initial recommendation text."),
            ("F2", 18, "2. Follow-up"),
            ("F1", 11, "Unchanged follow-up guidance."),
        ]
    )
    (data_dir / "guide.pdf").write_bytes(pdf_v1)
    _write_manifest(manifest_path, "guide", pdf_v1)

    store = FakeCorpusAndEmbeddingStore()
    fake_model = FakeEmbeddingModel(version="1", dimensions=4)
    embed_step = EmbedDocumentVersionUseCase(
        model=fake_model, repository=store, batch_size=1
    )
    use_case = IngestCorpusUseCase(
        manifest_loader=load_source_manifest,
        admission_checker=check_directory_admission,
        pdf_loader=PdfMinerLoader(),
        chunker=SectionChunker(),
        repository=store,
        embedding_step=embed_step,
    )

    first = use_case.execute(data_dir=data_dir, manifest_path=manifest_path)
    assert first.outcomes[0].embeddings_generated == 2
    assert first.outcomes[0].embeddings_reused == 0
    assert len(fake_model.calls) == 2

    # Second run without changes makes zero embedding calls.
    second = use_case.execute(data_dir=data_dir, manifest_path=manifest_path)
    assert second.outcomes[0].embeddings_generated == 0
    assert second.outcomes[0].embeddings_reused == 0
    assert len(fake_model.calls) == 2

    # Change only Section 1; Section 2 keeps the same content_hash and is reused.
    pdf_v2 = _simple_pdf(
        [
            ("F2", 18, "1. Scope"),
            ("F1", 11, "Revised recommendation text."),
            ("F2", 18, "2. Follow-up"),
            ("F1", 11, "Unchanged follow-up guidance."),
        ]
    )
    (data_dir / "guide.pdf").write_bytes(pdf_v2)
    _write_manifest(manifest_path, "guide", pdf_v2)

    third = use_case.execute(data_dir=data_dir, manifest_path=manifest_path)
    assert third.outcomes[0].embeddings_generated == 1
    assert third.outcomes[0].embeddings_reused == 1
    assert len(fake_model.calls) == 3
    assert fake_model.calls[-1] == ("Revised recommendation text.",)

    # Registering a second model embeds all chunks of the existing version cleanly.
    second_model = FakeEmbeddingModel(version="2", dimensions=6)
    second_use_case = IngestCorpusUseCase(
        manifest_loader=load_source_manifest,
        admission_checker=check_directory_admission,
        pdf_loader=PdfMinerLoader(),
        chunker=SectionChunker(),
        repository=store,
        embedding_step=EmbedDocumentVersionUseCase(
            model=second_model, repository=store
        ),
    )
    fourth = second_use_case.execute(data_dir=data_dir, manifest_path=manifest_path)
    assert fourth.outcomes[0].status == "skipped"
    assert fourth.outcomes[0].embeddings_generated == 2
    assert len(second_model.calls) == 1


def test_dimension_mismatch_and_pgvector_formatting() -> None:
    store = FakeCorpusAndEmbeddingStore()
    m1 = FakeEmbeddingModel(version="1", dimensions=4)
    EmbedDocumentVersionUseCase(model=m1, repository=store).execute("s", 99)

    m1_wrong_dims = FakeEmbeddingModel(version="1", dimensions=8)
    with pytest.raises(ValueError, match="dimension"):
        EmbedDocumentVersionUseCase(model=m1_wrong_dims, repository=store).execute(
            "s", 99
        )

    assert format_pgvector((0.5, -0.25, 1.0)) == "[0.5,-0.25,1.0]"
