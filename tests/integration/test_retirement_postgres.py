"""Integration tests for source retirement and CMP-019 report in PostgreSQL."""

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
    build_non_commercial_report_use_case,
    build_publish_use_case,
    build_retire_use_case,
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


def _manifest_entry(
    source_id: str,
    pdf_bytes: bytes,
    *,
    license_name: str,
    non_commercial: bool,
    permission_ref: str | None = None,
) -> dict[str, Any]:
    entry: dict[str, Any] = {
        "id": source_id,
        "kind": "guideline",
        "title": f"Title {source_id}",
        "holder": "Sociedad",
        "url": f"https://example.org/{source_id}.pdf",
        "license": license_name,
        "license_url": "https://creativecommons.org/licenses/by-nc-nd/4.0/",
        "license_checked_at": "2026-12-03",
        "tdm_reservation": "none",
        "tdm_checked_at": "2026-12-03",
        "non_commercial": non_commercial,
        "language": "es",
        "sha256": hashlib.sha256(pdf_bytes).hexdigest(),
        "downloaded_at": "2026-12-07",
    }
    if permission_ref is not None:
        entry["permission_ref"] = permission_ref
    return entry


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


def test_retire_is_non_destructive_and_updates_non_commercial_report_in_postgres(
    tmp_path: Path, ingest_engine: Engine, query_engine: Engine
) -> None:
    data_dir = tmp_path / "data"
    data_dir.mkdir()
    manifest_path = data_dir / "sources.manifest.yaml"

    pdf_nc_no_perm = _simple_pdf(
        [("F2", 18, "1. Guia"), ("F1", 11, "Fuente no comercial sin permiso.")]
    )
    pdf_nc_with_perm = _simple_pdf(
        [("F2", 18, "1. Guia"), ("F1", 11, "Fuente no comercial con permiso.")]
    )
    pdf_comm = _simple_pdf(
        [("F2", 18, "1. Guia"), ("F1", 11, "Fuente comercial permitida.")]
    )
    pdf_nc_staging = _simple_pdf(
        [("F2", 18, "1. Guia"), ("F1", 11, "Fuente no comercial solo en staging.")]
    )

    (data_dir / "nc-no-perm.pdf").write_bytes(pdf_nc_no_perm)
    (data_dir / "nc-with-perm.pdf").write_bytes(pdf_nc_with_perm)
    (data_dir / "comm-ok.pdf").write_bytes(pdf_comm)
    (data_dir / "nc-staging.pdf").write_bytes(pdf_nc_staging)
    _write_manifest(
        manifest_path,
        [
            _manifest_entry(
                "nc-no-perm",
                pdf_nc_no_perm,
                license_name="CC-BY-NC-ND-4.0",
                non_commercial=True,
            ),
            _manifest_entry(
                "nc-with-perm",
                pdf_nc_with_perm,
                license_name="CC-BY-NC-4.0",
                non_commercial=True,
                permission_ref="PERM-2026-01",
            ),
            _manifest_entry(
                "comm-ok",
                pdf_comm,
                license_name="CC-BY-4.0",
                non_commercial=False,
            ),
            _manifest_entry(
                "nc-staging",
                pdf_nc_staging,
                license_name="CC-BY-NC-ND-4.0",
                non_commercial=True,
            ),
        ],
    )

    ingest_uc = build_ingest_use_case(ingest_engine)
    validate_uc = build_validate_use_case(ingest_engine)
    review_uc = build_review_use_case(ingest_engine)
    publish_uc = build_publish_use_case(ingest_engine)
    retire_uc = build_retire_use_case(ingest_engine)
    report_uc = build_non_commercial_report_use_case(ingest_engine)

    assert (
        ingest_uc.execute(data_dir=data_dir, manifest_path=manifest_path).ingested_count
        == 4
    )

    for source_id in ("nc-no-perm", "nc-with-perm", "comm-ok"):
        assert not validate_uc.execute(
            manifest_path=manifest_path, source_id=source_id
        ).has_failures
        assert not review_uc.approve(source_id=source_id).has_failures
        assert not publish_uc.publish(source_id=source_id).has_failures

    before_report = report_uc.execute()
    assert before_report.total_count == 2
    assert before_report.with_permission_count == 1
    assert before_report.without_permission_count == 1
    assert [item.source_id for item in before_report.sources] == [
        "nc-no-perm",
        "nc-with-perm",
    ]
    assert before_report.sources[0].has_permission is False
    assert before_report.sources[1].has_permission is True
    assert before_report.sources[1].permission_ref == "PERM-2026-01"

    retired = retire_uc.execute(source_id="nc-no-perm")
    assert retired.found is True
    assert retired.versions_retired == 1
    assert retired.chunks_retired == 1

    with query_engine.connect() as conn:
        source_exists = conn.execute(
            text("SELECT count(*) FROM source WHERE id = 'nc-no-perm'")
        ).scalar_one()
        assert source_exists == 1

        dv_row = (
            conn.execute(
                text(
                    "SELECT status, retired_at FROM document_version "
                    "WHERE source_id = 'nc-no-perm'"
                )
            )
            .mappings()
            .one()
        )
        assert dv_row["status"] == "retired"
        assert dv_row["retired_at"] is not None

        chunk_row = (
            conn.execute(
                text(
                    "SELECT status, retired_at FROM chunk "
                    "WHERE source_id = 'nc-no-perm'"
                )
            )
            .mappings()
            .one()
        )
        assert chunk_row["status"] == "retired"
        assert chunk_row["retired_at"] is not None

    # Idempotent repeat preserves retired_at and reports 0 newly retired.
    repeated = retire_uc.execute(source_id="nc-no-perm")
    assert repeated.found is True
    assert repeated.versions_retired == 0
    assert repeated.chunks_retired == 0
    assert repeated.already_retired_versions == 1

    with query_engine.connect() as conn:
        dv_retired_after = conn.execute(
            text(
                "SELECT retired_at FROM document_version WHERE source_id = 'nc-no-perm'"
            )
        ).scalar_one()
        assert dv_retired_after == dv_row["retired_at"]

    after_report = report_uc.execute()
    assert after_report.total_count == 1
    assert after_report.with_permission_count == 1
    assert after_report.without_permission_count == 0
    assert [item.source_id for item in after_report.sources] == ["nc-with-perm"]
