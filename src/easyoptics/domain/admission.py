"""Domain types for source admission checks before ingestion (CMP-018, T-04)."""

from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path

from easyoptics.domain.manifest import ManifestSource


class RejectionReason(StrEnum):
    """Reasons why a candidate source file is rejected before ingestion."""

    FILE_NOT_FOUND = "file_not_found"
    NOT_IN_MANIFEST = "not_in_manifest"
    SHA256_MISMATCH = "sha256_mismatch"
    MISSING_LICENSE = "missing_license"
    TDM_RESERVED = "tdm_reserved"


@dataclass(frozen=True, slots=True)
class AdmittedSource:
    """Verified source file cleared for ingestion."""

    file_path: Path
    source: ManifestSource
    sha256: str


@dataclass(frozen=True, slots=True)
class RejectedSource:
    """Rejected candidate source file with reason and optional computed hash."""

    file_path: Path
    source_id: str
    reason: RejectionReason
    message: str
    actual_sha256: str | None = None


@dataclass(frozen=True, slots=True)
class DirectoryAdmissionReport:
    """Result of checking all candidate files in a directory against a manifest."""

    admitted: tuple[AdmittedSource, ...]
    rejected: tuple[RejectedSource, ...]


class SourceAdmissionError(ValueError):
    """Raised when a candidate file fails admission checks."""

    def __init__(self, rejection: RejectedSource) -> None:
        """Initialize the error from a structured `RejectedSource`."""
        self.rejection = rejection
        super().__init__(
            f"Source '{rejection.source_id}' ({rejection.file_path}) rejected "
            f"[{rejection.reason.value}]: {rejection.message}"
        )
