"""Integration tests for incremental corpus ingestion using `easyoptics_ingest`."""

import hashlib
from collections.abc import Iterator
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


def _write_manifest(path: Path, entries: list[dict[str, Any]]) -> None:
    path.write_text(
        yaml.safe_dump({"sources": entries}, sort_keys=False),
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


def test_incremental_ingestion_roundtrip_and_versioning(
    tmp_path: Path, ingest_engine: Engine, query_engine: Engine
) -> None:
    data_dir = tmp_path / "data"
    data_dir.mkdir()
    manifest_path = data_dir / "sources.manifest.yaml"

    pdf_v1 = _simple_pdf(
        [
            ("F2", 18, "1. Terapia"),
            ("F1", 11, "Las lagrimas artificiales mejoran los sintomas."),
        ]
    )
    (data_dir / "guia-es.pdf").write_bytes(pdf_v1)
    entry_v1: dict[str, Any] = {
        "id": "guia-es",
        "kind": "guideline",
        "title": "Guia ES",
        "holder": "Sociedad",
        "url": "https://example.org/guia.pdf",
        "license": "CC-BY-4.0",
        "license_url": "https://creativecommons.org/licenses/by/4.0/",
        "license_checked_at": "2026-12-03",
        "tdm_reservation": "none",
        "tdm_checked_at": "2026-12-03",
        "non_commercial": False,
        "language": "es",
        "sha256": hashlib.sha256(pdf_v1).hexdigest(),
        "downloaded_at": "2026-12-07",
    }
    _write_manifest(manifest_path, [entry_v1])

    use_case = build_ingest_use_case(ingest_engine)
    first = use_case.execute(data_dir=data_dir, manifest_path=manifest_path)
    assert first.ingested_count == 1
    assert first.skipped_count == 0

    second = use_case.execute(data_dir=data_dir, manifest_path=manifest_path)
    assert second.ingested_count == 0
    assert second.skipped_count == 1

    with query_engine.connect() as conn:
        statuses = conn.execute(
            text("SELECT status FROM document_version WHERE source_id = 'guia-es'")
        ).scalars()
        assert list(statuses) == ["staging"]
        matched = conn.execute(
            text(
                "SELECT count(*) FROM chunk "
                "WHERE search_vector @@ plainto_tsquery('spanish', :q)"
            ),
            {"q": "lagrima"},
        ).scalar_one()
        assert matched == 1

    pdf_v2 = _simple_pdf(
        [
            ("F2", 18, "1. Terapia"),
            ("F1", 11, "Actualizacion de recomendacion sobre osmolaridad."),
        ]
    )
    (data_dir / "guia-es.pdf").write_bytes(pdf_v2)
    entry_v2 = {**entry_v1, "sha256": hashlib.sha256(pdf_v2).hexdigest()}
    _write_manifest(manifest_path, [entry_v2])

    third = use_case.execute(data_dir=data_dir, manifest_path=manifest_path)
    assert third.ingested_count == 1
    with query_engine.connect() as conn:
        version_count = conn.execute(
            text("SELECT count(*) FROM document_version WHERE source_id = 'guia-es'")
        ).scalar_one()
        assert version_count == 2
