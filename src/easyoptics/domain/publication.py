"""Domain types and port for corpus review and publication (HU-002-07, ADR 0009)."""

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import Protocol

from easyoptics.domain.validation import ReviewStatus


class TransitionFailureReason(StrEnum):
    """Structured reasons why a review or publish transition is rejected."""

    NOT_FOUND = "not_found"
    INVALID_STATUS = "invalid_status"
    NO_CHUNKS = "no_chunks"
    INCONSISTENT_CHUNKS = "inconsistent_chunks"


@dataclass(frozen=True, slots=True)
class ValidatedVersionSummary:
    """Summary of a `validated` document version awaiting expert review."""

    document_version_id: int
    source_id: str
    source_kind: str
    title: str
    language: str
    market: str | None
    sha256: str
    chunk_count: int
    validated_at: datetime | None


@dataclass(frozen=True, slots=True)
class TransitionOutcome:
    """Outcome of attempting to transition one `document_version`."""

    document_version_id: int
    source_id: str | None
    previous_status: str | None
    new_status: str
    chunks_updated: int
    retired_previous_version_ids: tuple[int, ...] = ()
    failure_reason: TransitionFailureReason | None = None
    message: str | None = None

    @property
    def succeeded(self) -> bool:
        """Return True when the state transition succeeded."""
        return self.failure_reason is None


class CorpusPublicationRepository(Protocol):
    """Persistence port for `validated -> reviewed -> published` transitions."""

    def list_validated(
        self, source_id: str | None = None
    ) -> tuple[ValidatedVersionSummary, ...]:
        """Return `validated` document versions awaiting review."""
        ...

    def resolve_version_ids(
        self, source_id: str, expected_status: ReviewStatus
    ) -> tuple[int, ...]:
        """Return version IDs for `source_id` matching `expected_status`."""
        ...

    def mark_reviewed(self, document_version_id: int) -> TransitionOutcome:
        """Transition a `validated` version and its chunks to `reviewed`."""
        ...

    def publish_version(
        self, document_version_id: int, *, retire_previous: bool = True
    ) -> TransitionOutcome:
        """Transition a `reviewed` version to `published`."""
        ...
