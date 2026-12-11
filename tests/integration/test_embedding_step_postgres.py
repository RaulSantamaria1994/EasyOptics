"""Integration tests for selective embedding step using `easyoptics_ingest`."""

import hashlib
import math
from collections.abc import Iterator, Sequence
from pathlib import Path
from typing import Any

import pytest
import yaml
from alembic import command
from alembic.config import Config
from conftest import INGEST_PASSWORD_VAR, QUERY_PASSWORD_VAR, required_env
from sqlalchemy import Engine, create_engine, make_url, text
from sqlalchemy.pool import NullPool

from easyoptics.bootstrap import build_ingest_use_case
from easyoptics.domain.embeddings import EmbeddingModelInfo

pytestmark = pytest.mark.integration

QUERY_ROLE = "easyoptics_query"
INGEST_ROLE = "easyoptics_ingest"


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


@pytest.fixture
def migrated_db(alembic_config: Config, test_database_url: str) -> Iterator[str]:
    command.upgrade(alembic_config, "head")
    try:
        yield test_database_url
    finally:
        command.downgrade(alembic_config, "base")


@pytest.fixture
def ingest_engine(migrated_db: str) -> Iterator[Engine]:
    url = make_url(migrated_db).set(
        username=INGEST_ROLE, password=required_env(INGEST_PASSWORD_VAR)
    )
    engine = create_engine(url, poolclass=NullPool)
    yield engine
    engine.dispose()


@pytest.fixture
def query_engine(migrated_db: str) -> Iterator[Engine]:
    url = make_url(migrated_db).set(
        username=QUERY_ROLE, password=required_env(QUERY_PASSWORD_VAR)
    )
    engine = create_engine(url, poolclass=NullPool)
    yield engine
    engine.dispose()


class _LocalFakeEmbeddingModel:
    def __init__(self, version: str = "1", dimensions: int = 4) -> None:
        self._info = EmbeddingModelInfo(
            provider="fake",
            name="integration-hash",
            version=version,
            dimensions=dimensions,
        )
        self.calls: list[tuple[str, ...]] = []

    @property
    def model_info(self) -> EmbeddingModelInfo:
        return self._info

    def embed(self, texts: Sequence[str]) -> list[tuple[float, ...]]:
        self.calls.append(tuple(texts))
        vectors: list[tuple[float, ...]] = []
        for text_item in texts:
            digest = hashlib.sha256(text_item.encode("utf-8")).digest()
            raw = [
                int.from_bytes(digest[i * 4 : (i + 1) * 4], "big") / 0xFFFFFFFF
                for i in range(self._info.dimensions)
            ]
            norm = math.sqrt(sum(v * v for v in raw)) or 1.0
            vectors.append(tuple(v / norm for v in raw))
        return vectors


def test_selective_embedding_step_in_postgres(
    tmp_path: Path, ingest_engine: Engine, query_engine: Engine
) -> None:
    data_dir = tmp_path / "data"
    data_dir.mkdir()
    manifest_path = data_dir / "sources.manifest.yaml"

    pdf_v1 = _simple_pdf(
        [
            ("F2", 18, "1. Scope"),
            ("F1", 11, "Initial diagnostic statement."),
            ("F2", 18, "2. Treatment"),
            ("F1", 11, "Preservative free artificial tears."),
        ]
    )
    (data_dir / "guide.pdf").write_bytes(pdf_v1)
    _write_manifest(manifest_path, "guide", pdf_v1)

    fake_model = _LocalFakeEmbeddingModel(version="1", dimensions=4)
    use_case = build_ingest_use_case(ingest_engine, embedding_model=fake_model)

    first = use_case.execute(data_dir=data_dir, manifest_path=manifest_path)
    assert first.outcomes[0].embeddings_generated == 2
    assert first.outcomes[0].embeddings_reused == 0
    assert len(fake_model.calls) == 1

    second = use_case.execute(data_dir=data_dir, manifest_path=manifest_path)
    assert second.outcomes[0].embeddings_generated == 0
    assert second.outcomes[0].embeddings_reused == 0
    assert len(fake_model.calls) == 1

    pdf_v2 = _simple_pdf(
        [
            ("F2", 18, "1. Scope"),
            ("F1", 11, "Updated diagnostic statement."),
            ("F2", 18, "2. Treatment"),
            ("F1", 11, "Preservative free artificial tears."),
        ]
    )
    (data_dir / "guide.pdf").write_bytes(pdf_v2)
    _write_manifest(manifest_path, "guide", pdf_v2)

    third = use_case.execute(data_dir=data_dir, manifest_path=manifest_path)
    assert third.outcomes[0].embeddings_generated == 1
    assert third.outcomes[0].embeddings_reused == 1
    assert len(fake_model.calls) == 2
    assert fake_model.calls[-1] == ("Updated diagnostic statement.",)

    with query_engine.connect() as conn:
        count = conn.execute(text("SELECT count(*) FROM chunk_embedding")).scalar_one()
        assert count == 4
