"""Domain types, validation rules, and port for automatic validation (HU-002-07)."""

import hashlib
import string
from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum
from typing import Protocol

from easyoptics.domain.admission import check_source_rights
from easyoptics.domain.manifest import ManifestSource, SourceKind

_HEX_DIGITS = frozenset(string.hexdigits)


class ReviewStatus(StrEnum):
    """Lifecycle review statuses defined in `docs/DATA-MODEL.md`."""

    STAGING = "staging"
    VALIDATED = "validated"
    REVIEWED = "reviewed"
    PUBLISHED = "published"
    RETIRED = "retired"


@dataclass(frozen=True, slots=True)
class ValidationCheckFailure:
    """Single quality or integrity check failure detected during validation."""

    check: str
    message: str
    chunk_id: int | None = None


@dataclass(frozen=True, slots=True)
class StagingChunk:
    """Persisted chunk record inspected before promoting a document to `validated`."""

    id: int
    stable_id: str
    chunk_index: int
    section_path: tuple[str, ...]
    page_start: int
    page_end: int
    content: str
    content_hash: str
    status: str
    has_search_vector: bool


@dataclass(frozen=True, slots=True)
class StagingDocumentVersion:
    """Persisted `document_version` record in `staging` with its source kind."""

    id: int
    source_id: str
    source_kind: str
    sha256: str
    language: str
    market: str | None
    status: str


@dataclass(frozen=True, slots=True)
class StagingDocumentBundle:
    """Document version paired with all its persisted chunks."""

    version: StagingDocumentVersion
    chunks: tuple[StagingChunk, ...]


@dataclass(frozen=True, slots=True)
class DocumentValidationOutcome:
    """Result of evaluating all automatic validation checks for one document version."""

    source_id: str
    document_version_id: int
    failures: tuple[ValidationCheckFailure, ...]
    chunks_checked: int

    @property
    def passed(self) -> bool:
        """Return True when no validation checks failed."""
        return not self.failures


@dataclass(frozen=True, slots=True)
class ValidationReport:
    """Aggregated outcome across all evaluated `staging` document versions."""

    outcomes: tuple[DocumentValidationOutcome, ...]

    @property
    def validated_count(self) -> int:
        """Number of document versions that passed all checks."""
        return sum(1 for item in self.outcomes if item.passed)

    @property
    def failed_count(self) -> int:
        """Number of document versions blocked in `staging`."""
        return sum(1 for item in self.outcomes if not item.passed)

    @property
    def has_failures(self) -> bool:
        """Return True when at least one document version failed validation."""
        return any(not item.passed for item in self.outcomes)


class CorpusValidationRepository(Protocol):
    """Persistence port for automatic `staging -> validated` transitions."""

    def list_staging_documents(
        self, source_id: str | None = None
    ) -> tuple[StagingDocumentBundle, ...]:
        """Return `staging` document versions and their chunks."""
        ...

    def promote_to_validated(self, document_version_id: int) -> bool:
        """Promote a `staging` document version and its chunks to `validated`."""
        ...


def _is_valid_sha256(value: str) -> bool:
    return len(value) == 64 and all(ch in _HEX_DIGITS for ch in value)


def _check_document(
    version: StagingDocumentVersion,
    chunks: Sequence[StagingChunk],
    manifest_source: ManifestSource | None,
) -> list[ValidationCheckFailure]:
    failures: list[ValidationCheckFailure] = []
    if version.status != ReviewStatus.STAGING.value:
        failures.append(
            ValidationCheckFailure(
                check="document_status",
                message=f"expected status 'staging', got {version.status!r}",
            )
        )
    if not _is_valid_sha256(version.sha256):
        failures.append(
            ValidationCheckFailure(
                check="document_sha256",
                message="document_version sha256 must be a 64-character hex digest",
            )
        )
    if not version.language.strip():
        failures.append(
            ValidationCheckFailure(
                check="document_language",
                message="document_version language must not be empty",
            )
        )
    if version.source_kind == SourceKind.CATALOG.value:
        failures.append(
            ValidationCheckFailure(
                check="document_kind",
                message="catalog sources are validated in F6, not corpus validation",
            )
        )
    if (
        version.source_kind == SourceKind.DATASHEET.value
        and not (version.market or "").strip()
    ):
        failures.append(
            ValidationCheckFailure(
                check="document_market",
                message="datasheet document_version requires a non-empty market",
            )
        )

    if manifest_source is None:
        failures.append(
            ValidationCheckFailure(
                check="manifest_presence",
                message=f"source '{version.source_id}' is not present in manifest",
            )
        )
    else:
        rights_issue = check_source_rights(manifest_source)
        if rights_issue is not None:
            _reason, message = rights_issue
            failures.append(
                ValidationCheckFailure(check="manifest_rights", message=message)
            )
        if manifest_source.kind is SourceKind.CATALOG:
            failures.append(
                ValidationCheckFailure(
                    check="manifest_kind",
                    message="manifest source has kind 'catalog'",
                )
            )
        if manifest_source.sha256.casefold() != version.sha256.casefold():
            failures.append(
                ValidationCheckFailure(
                    check="manifest_sha256",
                    message=(
                        "document_version sha256 does not match manifest sha256 "
                        f"({manifest_source.sha256})"
                    ),
                )
            )

    if not chunks:
        failures.append(
            ValidationCheckFailure(
                check="chunks_present",
                message="document_version has no chunks",
            )
        )
    return failures


def _check_single_chunk(
    chunk: StagingChunk,
    seen_stable_ids: set[str],
) -> list[ValidationCheckFailure]:
    failures: list[ValidationCheckFailure] = []
    if chunk.status != ReviewStatus.STAGING.value:
        failures.append(
            ValidationCheckFailure(
                check="chunk_status",
                message=f"expected chunk status 'staging', got {chunk.status!r}",
                chunk_id=chunk.id,
            )
        )

    stable_id = chunk.stable_id.strip()
    if not stable_id:
        failures.append(
            ValidationCheckFailure(
                check="chunk_stable_id",
                message="chunk stable_id must not be empty",
                chunk_id=chunk.id,
            )
        )
    elif stable_id in seen_stable_ids:
        failures.append(
            ValidationCheckFailure(
                check="chunk_stable_id",
                message=f"duplicate stable_id {stable_id!r} in document_version",
                chunk_id=chunk.id,
            )
        )
    else:
        seen_stable_ids.add(stable_id)

    if chunk.chunk_index < 0:
        failures.append(
            ValidationCheckFailure(
                check="chunk_index",
                message=f"chunk_index must be >= 0, got {chunk.chunk_index}",
                chunk_id=chunk.id,
            )
        )

    if any(not segment.strip() for segment in chunk.section_path):
        failures.append(
            ValidationCheckFailure(
                check="chunk_section_path",
                message="section_path must not contain blank heading segments",
                chunk_id=chunk.id,
            )
        )

    if chunk.page_start < 1 or chunk.page_end < chunk.page_start:
        failures.append(
            ValidationCheckFailure(
                check="chunk_page_range",
                message=(
                    f"invalid page range ({chunk.page_start}..{chunk.page_end}); "
                    "expected 1 <= page_start <= page_end"
                ),
                chunk_id=chunk.id,
            )
        )

    if not chunk.content.strip():
        failures.append(
            ValidationCheckFailure(
                check="chunk_content",
                message="chunk content must not be empty",
                chunk_id=chunk.id,
            )
        )
    else:
        expected_hash = hashlib.sha256(chunk.content.encode("utf-8")).hexdigest()
        if chunk.content_hash.casefold() != expected_hash:
            failures.append(
                ValidationCheckFailure(
                    check="chunk_content_hash",
                    message="chunk content_hash does not match SHA-256 of content",
                    chunk_id=chunk.id,
                )
            )

    if not chunk.has_search_vector:
        failures.append(
            ValidationCheckFailure(
                check="chunk_search_vector",
                message="chunk search_vector must not be null",
                chunk_id=chunk.id,
            )
        )
    return failures


def validate_staging_document(
    bundle: StagingDocumentBundle,
    manifest_source: ManifestSource | None,
) -> DocumentValidationOutcome:
    """Run all automatic document and chunk quality checks for one version."""
    failures = _check_document(bundle.version, bundle.chunks, manifest_source)
    seen_stable_ids: set[str] = set()
    for chunk in bundle.chunks:
        failures.extend(_check_single_chunk(chunk, seen_stable_ids))

    if bundle.chunks:
        indices = sorted(chunk.chunk_index for chunk in bundle.chunks)
        if indices != list(range(len(bundle.chunks))):
            failures.append(
                ValidationCheckFailure(
                    check="chunk_index_sequence",
                    message="chunk_index values must be contiguous from 0 to N-1",
                )
            )

    return DocumentValidationOutcome(
        source_id=bundle.version.source_id,
        document_version_id=bundle.version.id,
        failures=tuple(failures),
        chunks_checked=len(bundle.chunks),
    )
