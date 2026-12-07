"""Integration tests for automatic validation against PostgreSQL."""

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

from easyoptics.bootstrap import build_ingest_use_case, build_validate_use_case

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


def _manifest_entry(source_id: str, pdf_bytes: bytes) -> dict[str, Any]:
    return {
        "id": source_id,
        "kind": "guideline",
        "title": f"Title {source_id}",
        "holder": "Sociedad",
        "url": f"https://example.org/{source_id}.pdf",
        "license": "CC-BY-4.0",
        "license_url": "https://creativecommons.org/licenses/by/4.0/",
        "license_checked_at": "2026-12-03",
        "tdm_reservation": "none",
        "tdm_checked_at": "2026-12-03",
        "non_commercial": False,
        "language": "es",
        "sha256": hashlib.sha256(pdf_bytes).hexdigest(),
        "downloaded_at": "2026-12-07",
    }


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


def test_validation_promotes_valid_and_blocks_corrupted_version_in_postgres(
    tmp_path: Path, ingest_engine: Engine, query_engine: Engine
) -> None:
    data_dir = tmp_path / "data"
    data_dir.mkdir()
    manifest_path = data_dir / "sources.manifest.yaml"

    pdf_ok = _simple_pdf(
        [
            ("F2", 18, "1. Diagnostico"),
            ("F1", 11, "La tincion corneal guia el manejo clinico."),
        ]
    )
    pdf_bad = _simple_pdf(
        [
            ("F2", 18, "1. Tratamiento"),
            ("F1", 11, "Las lagrimas sin conservantes reducen toxicidad."),
        ]
    )
    (data_dir / "guia-ok.pdf").write_bytes(pdf_ok)
    (data_dir / "guia-bad.pdf").write_bytes(pdf_bad)
    _write_manifest(
        manifest_path,
        [_manifest_entry("guia-ok", pdf_ok), _manifest_entry("guia-bad", pdf_bad)],
    )

    ingest_result = build_ingest_use_case(ingest_engine).execute(
        data_dir=data_dir, manifest_path=manifest_path
    )
    assert ingest_result.ingested_count == 2

    # Corrupt content_hash on guia-bad's chunk directly in staging.
    with ingest_engine.begin() as conn:
        conn.execute(
            text("UPDATE chunk SET content_hash = :bad WHERE source_id = 'guia-bad'"),
            {"bad": "0" * 64},
        )

    validate_use_case = build_validate_use_case(ingest_engine)
    result = validate_use_case.execute(manifest_path=manifest_path)

    assert result.has_failures
    assert result.validated_count == 1
    assert result.failed_count == 1

    with query_engine.connect() as conn:
        ok_row = (
            conn.execute(
                text(
                    "SELECT status, validated_at FROM document_version "
                    "WHERE source_id = 'guia-ok'"
                )
            )
            .mappings()
            .one()
        )
        assert ok_row["status"] == "validated"
        assert ok_row["validated_at"] is not None

        ok_chunks = list(
            conn.execute(
                text("SELECT status FROM chunk WHERE source_id = 'guia-ok'")
            ).scalars()
        )
        assert ok_chunks == ["validated"]

        bad_row = (
            conn.execute(
                text(
                    "SELECT status, validated_at FROM document_version "
                    "WHERE source_id = 'guia-bad'"
                )
            )
            .mappings()
            .one()
        )
        assert bad_row["status"] == "staging"
        assert bad_row["validated_at"] is None

        bad_chunks = list(
            conn.execute(
                text("SELECT status FROM chunk WHERE source_id = 'guia-bad'")
            ).scalars()
        )
        assert bad_chunks == ["staging"]

    # Filtering by source_id=guia-ok is now idempotent (already validated).
    second = validate_use_case.execute(manifest_path=manifest_path, source_id="guia-ok")
    assert not second.has_failures
    assert second.validated_count == 0
    assert second.failed_count == 0
