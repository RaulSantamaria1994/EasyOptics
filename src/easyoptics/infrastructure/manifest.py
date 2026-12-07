"""YAML loading and Pydantic v2 validation for `data/sources.manifest.yaml`."""

import re
from collections.abc import Mapping
from datetime import date, datetime
from pathlib import Path
from typing import Any

import yaml
from pydantic import (
    AnyHttpUrl,
    BaseModel,
    ConfigDict,
    Field,
    StrictBool,
    StrictStr,
    ValidationError,
    ValidationInfo,
    field_validator,
)

from easyoptics.domain.manifest import (
    ManifestFieldError,
    ManifestSource,
    ManifestValidationError,
    SourceKind,
    SourceManifest,
    TdmReservation,
)

_SHA256_RE = re.compile(r"^[0-9a-fA-F]{64}$")
_LANGUAGE_RE = re.compile(r"^[a-z]{2}$")
_MARKET_RE = re.compile(r"^[A-Z]{2}$")


def _parse_iso_date(value: Any) -> date:
    """Accept a `date` (not `datetime`) or an ISO 8601 `YYYY-MM-DD` string."""
    if isinstance(value, datetime):
        raise ValueError("expected a calendar date (YYYY-MM-DD), not a datetime")
    if isinstance(value, date):
        return value
    if isinstance(value, str):
        stripped = value.strip()
        if not stripped:
            raise ValueError("date cannot be blank")
        return date.fromisoformat(stripped)
    raise ValueError("expected an ISO 8601 date (YYYY-MM-DD)")


class _ManifestSourceModel(BaseModel):
    """Pydantic v2 schema matching `docs/compliance/DATA-SOURCES.md` section 2."""

    model_config = ConfigDict(extra="forbid")

    id: StrictStr
    kind: SourceKind
    title: StrictStr
    holder: StrictStr
    url: AnyHttpUrl
    doi: StrictStr | None = None
    license: StrictStr
    license_url: AnyHttpUrl
    license_checked_at: date
    tdm_reservation: TdmReservation
    tdm_checked_at: date
    permission_ref: StrictStr | None = None
    non_commercial: StrictBool
    language: StrictStr
    market: StrictStr | None = Field(default=None, validate_default=True)
    valid_from: date | None = Field(default=None, validate_default=True)
    sha256: StrictStr
    downloaded_at: date

    @field_validator("id", "title", "holder", "license", mode="after")
    @classmethod
    def _require_non_blank(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("must not be empty")
        return stripped

    @field_validator("doi", "permission_ref", mode="after")
    @classmethod
    def _strip_optional(cls, value: str | None) -> str | None:
        if value is None:
            return None
        stripped = value.strip()
        if not stripped:
            raise ValueError("must not be blank when provided")
        return stripped

    @field_validator(
        "license_checked_at",
        "tdm_checked_at",
        "downloaded_at",
        mode="before",
    )
    @classmethod
    def _validate_required_date(cls, value: Any) -> date:
        return _parse_iso_date(value)

    @field_validator("valid_from", mode="before")
    @classmethod
    def _validate_optional_date(cls, value: Any) -> date | None:
        if value is None:
            return None
        return _parse_iso_date(value)

    @field_validator("language", mode="after")
    @classmethod
    def _validate_language(cls, value: str) -> str:
        stripped = value.strip()
        if not _LANGUAGE_RE.match(stripped):
            raise ValueError("must be a lowercase ISO 639-1 two-letter code")
        return stripped

    @field_validator("market", mode="after")
    @classmethod
    def _validate_market(cls, value: str | None, info: ValidationInfo) -> str | None:
        kind = info.data.get("kind")
        if value is None:
            if kind in (SourceKind.DATASHEET, SourceKind.CATALOG):
                raise ValueError(f"field 'market' is required for kind '{kind.value}'")
            return None
        stripped = value.strip()
        if not _MARKET_RE.match(stripped):
            raise ValueError("must be an uppercase ISO 3166-1 alpha-2 code")
        return stripped

    @field_validator("valid_from", mode="after")
    @classmethod
    def _validate_valid_from_for_catalog(
        cls, value: date | None, info: ValidationInfo
    ) -> date | None:
        kind = info.data.get("kind")
        if value is None and kind is SourceKind.CATALOG:
            raise ValueError("field 'valid_from' is required for kind 'catalog'")
        return value

    @field_validator("sha256", mode="after")
    @classmethod
    def _validate_sha256(cls, value: str) -> str:
        stripped = value.strip()
        if not _SHA256_RE.match(stripped):
            raise ValueError("must be a 64-character hexadecimal SHA-256 digest")
        return stripped.lower()

    def to_domain(self) -> ManifestSource:
        """Convert the validated model to an immutable domain entity."""
        return ManifestSource(
            id=self.id,
            kind=self.kind,
            title=self.title,
            holder=self.holder,
            url=str(self.url),
            doi=self.doi,
            license=self.license,
            license_url=str(self.license_url),
            license_checked_at=self.license_checked_at,
            tdm_reservation=self.tdm_reservation,
            tdm_checked_at=self.tdm_checked_at,
            permission_ref=self.permission_ref,
            non_commercial=self.non_commercial,
            language=self.language,
            market=self.market,
            valid_from=self.valid_from,
            sha256=self.sha256,
            downloaded_at=self.downloaded_at,
        )


class _ManifestFileModel(BaseModel):
    """Top-level manifest structure (`sources: [...]`)."""

    model_config = ConfigDict(extra="forbid")

    sources: list[_ManifestSourceModel] = Field(...)


def _source_label(raw_data: Any, index: int) -> str:
    """Return the source id if available in raw YAML data, else `sources[i]`."""
    if isinstance(raw_data, Mapping):
        raw_sources = raw_data.get("sources")
        if isinstance(raw_sources, list) and 0 <= index < len(raw_sources):
            item = raw_sources[index]
            if isinstance(item, Mapping):
                raw_id = item.get("id")
                if isinstance(raw_id, str) and raw_id.strip():
                    return raw_id.strip()
    return f"sources[{index}]"


def _field_from_loc(loc: tuple[int | str, ...]) -> str:
    """Extract the field name from a Pydantic error location tuple."""
    if len(loc) >= 3 and loc[0] == "sources" and isinstance(loc[1], int):
        return ".".join(str(part) for part in loc[2:])
    if len(loc) == 2 and loc[0] == "sources" and isinstance(loc[1], int):
        return "<entry>"
    if loc:
        return ".".join(str(part) for part in loc)
    return "<root>"


def _translate_validation_error(
    exc: ValidationError, raw_data: Any
) -> tuple[ManifestFieldError, ...]:
    """Convert Pydantic validation errors into domain `ManifestFieldError` items."""
    errors: list[ManifestFieldError] = []
    for err in exc.errors(include_url=False):
        loc = err["loc"]
        if len(loc) >= 2 and loc[0] == "sources" and isinstance(loc[1], int):
            source = _source_label(raw_data, loc[1])
        else:
            source = "<manifest>"
        field = _field_from_loc(loc)
        errors.append(
            ManifestFieldError(source=source, field=field, message=err["msg"])
        )
    return tuple(errors)


def parse_source_manifest(raw_yaml: str) -> SourceManifest:
    """Parse and validate YAML text into a `SourceManifest`.

    Raises:
        ManifestValidationError: If YAML syntax, schema, or `id` uniqueness fails.
    """
    try:
        raw_data: Any = yaml.safe_load(raw_yaml)
    except yaml.YAMLError as exc:
        raise ManifestValidationError(
            (
                ManifestFieldError(
                    source="<manifest>",
                    field="<yaml>",
                    message=f"invalid YAML syntax: {exc}",
                ),
            )
        ) from exc

    if raw_data is None:
        raise ManifestValidationError(
            (
                ManifestFieldError(
                    source="<manifest>",
                    field="sources",
                    message="manifest is empty; expected a 'sources' list",
                ),
            )
        )

    try:
        model = _ManifestFileModel.model_validate(raw_data)
    except ValidationError as exc:
        raise ManifestValidationError(
            _translate_validation_error(exc, raw_data)
        ) from exc

    seen_ids: set[str] = set()
    duplicate_errors: list[ManifestFieldError] = []
    for entry in model.sources:
        if entry.id in seen_ids:
            duplicate_errors.append(
                ManifestFieldError(
                    source=entry.id,
                    field="id",
                    message=f"duplicate source id '{entry.id}'",
                )
            )
        else:
            seen_ids.add(entry.id)

    if duplicate_errors:
        raise ManifestValidationError(tuple(duplicate_errors))

    return SourceManifest(sources=tuple(entry.to_domain() for entry in model.sources))


def load_source_manifest(path: Path) -> SourceManifest:
    """Read `path` as UTF-8 and validate it as a `SourceManifest`."""
    content = path.read_text(encoding="utf-8")
    return parse_source_manifest(content)
