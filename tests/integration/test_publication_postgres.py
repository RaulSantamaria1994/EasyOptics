"""Integration tests for review and publication against PostgreSQL."""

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

from easyoptics.bootstrap import (
    build_ingest_use_case,
    build_publish_use_case,
    build_review_use_case,
    build_validate_use_case,
)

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


def test_review_publish_lifecycle_and_unreviewed_rejection_in_postgres(
    tmp_path: Path, ingest_engine: Engine, query_engine: Engine
) -> None:
    data_dir = tmp_path / "data"
    data_dir.mkdir()
    manifest_path = data_dir / "sources.manifest.yaml"

    pdf_v1 = _simple_pdf(
        [
            ("F2", 18, "1. Manejo"),
            ("F1", 11, "Version inicial de la guia clinica."),
        ]
    )
    (data_dir / "guia-clinica.pdf").write_bytes(pdf_v1)
    _write_manifest(manifest_path, [_manifest_entry("guia-clinica", pdf_v1)])

    ingest_uc = build_ingest_use_case(ingest_engine)
    validate_uc = build_validate_use_case(ingest_engine)
    review_uc = build_review_use_case(ingest_engine)
    publish_uc = build_publish_use_case(ingest_engine)

    ingest_v1 = ingest_uc.execute(data_dir=data_dir, manifest_path=manifest_path)
    v1_id = ingest_v1.outcomes[0].document_version_id
    assert not validate_uc.execute(manifest_path=manifest_path).has_failures

    listed = review_uc.list_validated()
    assert [item.document_version_id for item in listed.versions] == [v1_id]

    # Publishing a validated (not yet reviewed) version must fail.
    blocked = publish_uc.publish(version_id=v1_id)
    assert blocked.has_failures
    assert blocked.outcomes[0].failure_reason == "invalid_status"

    # Approve review then publish v1.
    reviewed = review_uc.approve(version_id=v1_id)
    assert not reviewed.has_failures
    assert review_uc.list_validated().versions == ()

    published = publish_uc.publish(version_id=v1_id)
    assert not published.has_failures

    with query_engine.connect() as conn:
        v1_row = (
            conn.execute(
                text(
                    "SELECT status, reviewed_at, published_at, retired_at "
                    "FROM document_version WHERE id = :id"
                ),
                {"id": v1_id},
            )
            .mappings()
            .one()
        )
        assert v1_row["status"] == "published"
        assert v1_row["reviewed_at"] is not None
        assert v1_row["published_at"] is not None
        assert v1_row["retired_at"] is None

    # Ingest, validate, review, and publish v2 -> v1 is automatically retired.
    pdf_v2 = _simple_pdf(
        [
            ("F2", 18, "1. Manejo"),
            ("F1", 11, "Segunda version actualizada de la guia."),
        ]
    )
    (data_dir / "guia-clinica.pdf").write_bytes(pdf_v2)
    _write_manifest(manifest_path, [_manifest_entry("guia-clinica", pdf_v2)])

    ingest_v2 = ingest_uc.execute(data_dir=data_dir, manifest_path=manifest_path)
    v2_id = ingest_v2.outcomes[0].document_version_id
    assert not validate_uc.execute(manifest_path=manifest_path).has_failures
    assert not review_uc.approve(source_id="guia-clinica").has_failures

    pub_v2 = publish_uc.publish(source_id="guia-clinica")
    assert not pub_v2.has_failures
    assert pub_v2.outcomes[0].retired_previous_version_ids == (v1_id,)

    with query_engine.connect() as conn:
        v1_after = (
            conn.execute(
                text("SELECT status, retired_at FROM document_version WHERE id = :id"),
                {"id": v1_id},
            )
            .mappings()
            .one()
        )
        assert v1_after["status"] == "retired"
        assert v1_after["retired_at"] is not None

        v1_chunks = list(
            conn.execute(
                text(
                    "SELECT status, retired_at FROM chunk "
                    "WHERE document_version_id = :id"
                ),
                {"id": v1_id},
            ).mappings()
        )
        assert all(
            c["status"] == "retired" and c["retired_at"] is not None for c in v1_chunks
        )

        v2_after = conn.execute(
            text("SELECT status FROM document_version WHERE id = :id"),
            {"id": v2_id},
        ).scalar_one()
        assert v2_after == "published"
