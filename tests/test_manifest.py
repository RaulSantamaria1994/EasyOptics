from datetime import date
from pathlib import Path
from typing import Any

import pytest
import yaml

from easyoptics.domain.admission import check_source_rights
from easyoptics.domain.manifest import (
    ManifestValidationError,
    SourceKind,
    TdmReservation,
)
from easyoptics.infrastructure.manifest import (
    load_source_manifest,
    parse_source_manifest,
)

REPO_ROOT = Path(__file__).resolve().parents[1]
VALID_SHA256 = "A" * 64


def base_guideline_entry(**overrides: Any) -> dict[str, Any]:
    entry: dict[str, Any] = {
        "id": "example-guideline-2025",
        "kind": "guideline",
        "title": "Example Clinical Guideline",
        "holder": "Example Society",
        "url": "https://example.org/guideline.pdf",
        "license": "CC-BY-4.0",
        "license_url": "https://creativecommons.org/licenses/by/4.0/",
        "license_checked_at": "2026-12-03",
        "tdm_reservation": "none",
        "tdm_checked_at": "2026-12-03",
        "non_commercial": False,
        "language": "en",
        "sha256": VALID_SHA256,
        "downloaded_at": "2026-12-07",
    }
    entry.update(overrides)
    return entry


def dump_manifest(*entries: dict[str, Any]) -> str:
    return yaml.safe_dump({"sources": list(entries)}, sort_keys=False)


EXCLUDED_DOIS = frozenset(
    {
        *(f"10.1016/j.clae.2021.02.0{i:02d}" for i in range(1, 11)),
        "10.1016/j.clae.2024.102254",
    }
)


def test_repo_manifest_file_loads_cleanly() -> None:
    manifest = load_source_manifest(REPO_ROOT / "data" / "sources.manifest.yaml")
    assert len(manifest.sources) >= 42
    for source in manifest.sources:
        assert check_source_rights(source) is None
        assert source.doi not in EXCLUDED_DOIS


def test_valid_guideline_datasheet_and_catalog_entries() -> None:
    raw = dump_manifest(
        base_guideline_entry(
            doi="10.1000/example",
            license="none",
            tdm_reservation="reserved",
            permission_ref="PERM-2026-01",
            non_commercial=True,
        ),
        base_guideline_entry(
            id="example-datasheet-es",
            kind="datasheet",
            market="ES",
            language="es",
        ),
        base_guideline_entry(
            id="example-catalog-es",
            kind="catalog",
            market="ES",
            valid_from="2026-01-01",
        ),
    )

    manifest = parse_source_manifest(raw)

    assert len(manifest.sources) == 3
    guideline = manifest.by_id("example-guideline-2025")
    assert guideline is not None
    assert guideline.kind is SourceKind.GUIDELINE
    assert guideline.tdm_reservation is TdmReservation.RESERVED
    assert guideline.permission_ref == "PERM-2026-01"
    assert guideline.sha256 == "a" * 64
    assert guideline.license_checked_at == date(2026, 12, 3)

    catalog = manifest.by_id("example-catalog-es")
    assert catalog is not None
    assert catalog.market == "ES"
    assert catalog.valid_from == date(2026, 1, 1)
    assert manifest.by_id("missing") is None


@pytest.mark.parametrize(
    "missing_field",
    [
        "id",
        "kind",
        "title",
        "holder",
        "url",
        "license",
        "license_url",
        "license_checked_at",
        "tdm_reservation",
        "tdm_checked_at",
        "non_commercial",
        "language",
        "sha256",
        "downloaded_at",
    ],
)
def test_missing_required_field_names_source_and_field(missing_field: str) -> None:
    entry = base_guideline_entry()
    del entry[missing_field]
    expected_source = "sources[0]" if missing_field == "id" else entry["id"]

    with pytest.raises(ManifestValidationError) as exc_info:
        parse_source_manifest(dump_manifest(entry))

    message = str(exc_info.value)
    assert expected_source in message
    assert missing_field in message
    assert any(
        err.source == expected_source and err.field == missing_field
        for err in exc_info.value.errors
    )


def test_datasheet_requires_market() -> None:
    entry = base_guideline_entry(id="ds-no-market", kind="datasheet")

    with pytest.raises(ManifestValidationError) as exc_info:
        parse_source_manifest(dump_manifest(entry))

    assert any(
        err.source == "ds-no-market" and err.field == "market"
        for err in exc_info.value.errors
    )


def test_catalog_requires_market_and_valid_from() -> None:
    entry = base_guideline_entry(id="cat-missing-fields", kind="catalog")

    with pytest.raises(ManifestValidationError) as exc_info:
        parse_source_manifest(dump_manifest(entry))

    fields = {(err.source, err.field) for err in exc_info.value.errors}
    assert ("cat-missing-fields", "market") in fields
    assert ("cat-missing-fields", "valid_from") in fields


@pytest.mark.parametrize(
    ("field", "bad_value"),
    [
        ("id", "   "),
        ("kind", "manual"),
        ("url", "ftp://example.org/file.pdf"),
        ("license_url", "not-a-url"),
        ("license_checked_at", "03-12-2026"),
        ("tdm_reservation", "maybe"),
        ("tdm_checked_at", "2026-12-03T10:00:00"),
        ("non_commercial", "false"),
        ("language", "EN"),
        ("market", "esp"),
        ("valid_from", "invalid"),
        ("sha256", "abc123"),
        ("downloaded_at", 20261207),
        ("doi", "   "),
    ],
)
def test_invalid_field_value_names_source_and_field(field: str, bad_value: Any) -> None:
    entry = base_guideline_entry(id="bad-entry")
    entry[field] = bad_value
    expected_source = "sources[0]" if field == "id" else "bad-entry"

    with pytest.raises(ManifestValidationError) as exc_info:
        parse_source_manifest(dump_manifest(entry))

    assert any(
        err.source == expected_source and err.field == field
        for err in exc_info.value.errors
    )


def test_duplicate_source_id_is_rejected_with_source_and_field() -> None:
    raw = dump_manifest(
        base_guideline_entry(id="dup-source"),
        base_guideline_entry(id="dup-source", title="Second Copy"),
    )

    with pytest.raises(ManifestValidationError) as exc_info:
        parse_source_manifest(raw)

    assert any(
        err.source == "dup-source" and err.field == "id"
        for err in exc_info.value.errors
    )


def test_unknown_field_is_rejected() -> None:
    entry = base_guideline_entry(id="extra-field-source", unexpected="value")

    with pytest.raises(ManifestValidationError) as exc_info:
        parse_source_manifest(dump_manifest(entry))

    assert any(
        err.source == "extra-field-source" and err.field == "unexpected"
        for err in exc_info.value.errors
    )


@pytest.mark.parametrize(
    "raw_yaml",
    [
        "",
        "sources: [\n",
        "items: []\n",
        "- id: bare-list\n",
    ],
)
def test_invalid_yaml_or_root_structure_is_rejected(raw_yaml: str) -> None:
    with pytest.raises(ManifestValidationError) as exc_info:
        parse_source_manifest(raw_yaml)

    assert exc_info.value.errors
