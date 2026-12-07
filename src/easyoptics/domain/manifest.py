"""Domain types for the source manifest (`data/sources.manifest.yaml`)."""

from dataclasses import dataclass
from datetime import date
from enum import StrEnum


class SourceKind(StrEnum):
    """Allowed document categories in the source manifest."""

    GUIDELINE = "guideline"
    DATASHEET = "datasheet"
    CATALOG = "catalog"


class TdmReservation(StrEnum):
    """Text and data mining reservation status recorded for a source."""

    NONE = "none"
    RESERVED = "reserved"
    UNKNOWN = "unknown"


@dataclass(frozen=True, slots=True)
class ManifestSource:
    """Single source entry defined in `docs/compliance/DATA-SOURCES.md`."""

    id: str
    kind: SourceKind
    title: str
    holder: str
    url: str
    doi: str | None
    license: str
    license_url: str
    license_checked_at: date
    tdm_reservation: TdmReservation
    tdm_checked_at: date
    permission_ref: str | None
    non_commercial: bool
    language: str
    market: str | None
    valid_from: date | None
    sha256: str
    downloaded_at: date


@dataclass(frozen=True, slots=True)
class SourceManifest:
    """Validated collection of registered sources."""

    sources: tuple[ManifestSource, ...]

    def by_id(self, source_id: str) -> ManifestSource | None:
        """Return the source matching `source_id`, or `None` if absent."""
        for source in self.sources:
            if source.id == source_id:
                return source
        return None


@dataclass(frozen=True, slots=True)
class ManifestFieldError:
    """Single validation error tied to a source and field."""

    source: str
    field: str
    message: str

    def __str__(self) -> str:
        """Format the error with source, field, and reason."""
        return f"source '{self.source}', field '{self.field}': {self.message}"


class ManifestValidationError(ValueError):
    """Raised when a source manifest fails schema or uniqueness validation."""

    def __init__(self, errors: tuple[ManifestFieldError, ...]) -> None:
        """Initialize the error with the non-empty list of field errors."""
        if not errors:
            raise ValueError("ManifestValidationError requires at least one error.")
        self.errors = errors
        details = "; ".join(str(error) for error in errors)
        super().__init__(f"Invalid source manifest: {details}")
