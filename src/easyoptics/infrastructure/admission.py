"""Source admission checks against `data/sources.manifest.yaml` (CMP-018, T-04)."""

import hashlib
from pathlib import Path

from easyoptics.domain.admission import (
    AdmittedSource,
    DirectoryAdmissionReport,
    RejectedSource,
    RejectionReason,
    SourceAdmissionError,
)
from easyoptics.domain.manifest import SourceManifest, TdmReservation

_MANIFEST_FILENAME = "sources.manifest.yaml"


def compute_sha256(path: Path) -> str:
    """Compute the lowercase hexadecimal SHA-256 digest of `path`."""
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest().lower()


def admit_source(
    file_path: Path,
    manifest: SourceManifest,
    *,
    source_id: str | None = None,
) -> AdmittedSource:
    """Verify manifest presence, SHA-256, license, and TDM status for `file_path`.

    Raises:
        SourceAdmissionError: If any admission check fails.
    """
    resolved_id = (source_id if source_id is not None else file_path.stem).strip()
    if not file_path.is_file():
        raise SourceAdmissionError(
            RejectedSource(
                file_path=file_path,
                source_id=resolved_id,
                reason=RejectionReason.FILE_NOT_FOUND,
                message="source file does not exist or is not a regular file",
            )
        )

    source = manifest.by_id(resolved_id)
    if source is None:
        raise SourceAdmissionError(
            RejectedSource(
                file_path=file_path,
                source_id=resolved_id,
                reason=RejectionReason.NOT_IN_MANIFEST,
                message="no matching entry in source manifest",
            )
        )

    actual_sha256 = compute_sha256(file_path)
    if actual_sha256 != source.sha256:
        raise SourceAdmissionError(
            RejectedSource(
                file_path=file_path,
                source_id=source.id,
                reason=RejectionReason.SHA256_MISMATCH,
                message=(
                    f"sha256 mismatch (expected {source.sha256}, got {actual_sha256})"
                ),
                actual_sha256=actual_sha256,
            )
        )

    if source.license.strip().casefold() == "none" and source.permission_ref is None:
        raise SourceAdmissionError(
            RejectedSource(
                file_path=file_path,
                source_id=source.id,
                reason=RejectionReason.MISSING_LICENSE,
                message="source has license 'none' without permission_ref",
                actual_sha256=actual_sha256,
            )
        )

    if (
        source.tdm_reservation is TdmReservation.RESERVED
        and source.permission_ref is None
    ):
        raise SourceAdmissionError(
            RejectedSource(
                file_path=file_path,
                source_id=source.id,
                reason=RejectionReason.TDM_RESERVED,
                message="source has tdm_reservation 'reserved' without permission_ref",
                actual_sha256=actual_sha256,
            )
        )

    return AdmittedSource(file_path=file_path, source=source, sha256=actual_sha256)


def check_directory_admission(
    data_dir: Path,
    manifest: SourceManifest,
    *,
    extensions: tuple[str, ...] = (".pdf",),
) -> DirectoryAdmissionReport:
    """Validate all candidate files under `data_dir` against `manifest`."""
    normalized_exts = tuple(ext.casefold() for ext in extensions)
    admitted: list[AdmittedSource] = []
    rejected: list[RejectedSource] = []

    if not data_dir.is_dir():
        return DirectoryAdmissionReport(admitted=(), rejected=())

    for candidate in sorted(data_dir.rglob("*")):
        if not candidate.is_file():
            continue
        if candidate.name == _MANIFEST_FILENAME:
            continue
        if candidate.suffix.casefold() not in normalized_exts:
            continue
        try:
            admitted.append(admit_source(candidate, manifest))
        except SourceAdmissionError as exc:
            rejected.append(exc.rejection)

    return DirectoryAdmissionReport(
        admitted=tuple(admitted),
        rejected=tuple(rejected),
    )
