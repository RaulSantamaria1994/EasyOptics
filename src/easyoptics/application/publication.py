"""Application use cases for corpus review and publication (HU-002-07)."""

from collections.abc import Callable
from dataclasses import dataclass

from easyoptics.domain.publication import (
    CorpusPublicationRepository,
    TransitionOutcome,
)
from easyoptics.domain.validation import ReviewStatus


@dataclass(frozen=True, slots=True)
class ValidatedVersionView:
    """Presentation-safe summary of a `validated` document version."""

    document_version_id: int
    source_id: str
    source_kind: str
    title: str
    language: str
    market: str | None
    sha256: str
    chunk_count: int
    validated_at: str | None


@dataclass(frozen=True, slots=True)
class ListValidatedResult:
    """Presentation-safe list of `validated` document versions."""

    versions: tuple[ValidatedVersionView, ...]


@dataclass(frozen=True, slots=True)
class TransitionResultView:
    """Presentation-safe result for a single review or publish transition."""

    document_version_id: int
    source_id: str | None
    previous_status: str | None
    new_status: str
    chunks_updated: int
    retired_previous_version_ids: tuple[int, ...]
    succeeded: bool
    failure_reason: str | None
    message: str | None


@dataclass(frozen=True, slots=True)
class PublicationCommandResult:
    """Presentation-safe summary returned by review and publish commands."""

    action: str
    outcomes: tuple[TransitionResultView, ...]
    missing_source_id: str | None = None

    @property
    def updated_count(self) -> int:
        """Count of document versions that transitioned successfully."""
        return sum(1 for item in self.outcomes if item.succeeded)

    @property
    def failed_count(self) -> int:
        """Count of failed transition attempts."""
        return sum(1 for item in self.outcomes if not item.succeeded)

    @property
    def has_failures(self) -> bool:
        """Return True if target source had no match or any transition failed."""
        return self.missing_source_id is not None or any(
            not item.succeeded for item in self.outcomes
        )


def _to_view(outcome: TransitionOutcome) -> TransitionResultView:
    return TransitionResultView(
        document_version_id=outcome.document_version_id,
        source_id=outcome.source_id,
        previous_status=outcome.previous_status,
        new_status=outcome.new_status,
        chunks_updated=outcome.chunks_updated,
        retired_previous_version_ids=outcome.retired_previous_version_ids,
        succeeded=outcome.succeeded,
        failure_reason=(
            outcome.failure_reason.value if outcome.failure_reason is not None else None
        ),
        message=outcome.message,
    )


def _run_transition(
    *,
    action: str,
    repository: CorpusPublicationRepository,
    expected_status: ReviewStatus,
    version_id: int | None,
    source_id: str | None,
    transition_fn: Callable[[int], TransitionOutcome],
) -> PublicationCommandResult:
    if version_id is not None and source_id is not None:
        raise ValueError("Specify exactly one of version_id or source_id.")

    if version_id is not None:
        outcome = transition_fn(version_id)
        return PublicationCommandResult(
            action=action,
            outcomes=(_to_view(outcome),),
        )

    if source_id is None:
        raise ValueError("Specify exactly one of version_id or source_id.")

    target_ids = repository.resolve_version_ids(source_id, expected_status)
    if not target_ids:
        return PublicationCommandResult(
            action=action,
            outcomes=(),
            missing_source_id=source_id,
        )

    return PublicationCommandResult(
        action=action,
        outcomes=tuple(_to_view(transition_fn(vid)) for vid in target_ids),
    )


class ReviewCorpusUseCase:
    """List `validated` document versions and mark reviewed ones as `reviewed`."""

    def __init__(self, *, repository: CorpusPublicationRepository) -> None:
        """Inject the publication repository port."""
        self._repository = repository

    def list_validated(self, *, source_id: str | None = None) -> ListValidatedResult:
        """Return all `validated` document versions awaiting review."""
        summaries = self._repository.list_validated(source_id=source_id)
        return ListValidatedResult(
            versions=tuple(
                ValidatedVersionView(
                    document_version_id=item.document_version_id,
                    source_id=item.source_id,
                    source_kind=item.source_kind,
                    title=item.title,
                    language=item.language,
                    market=item.market,
                    sha256=item.sha256,
                    chunk_count=item.chunk_count,
                    validated_at=(
                        item.validated_at.isoformat()
                        if item.validated_at is not None
                        else None
                    ),
                )
                for item in summaries
            )
        )

    def approve(
        self,
        *,
        version_id: int | None = None,
        source_id: str | None = None,
    ) -> PublicationCommandResult:
        """Mark target `validated` document version(s) as `reviewed`."""
        return _run_transition(
            action="review",
            repository=self._repository,
            expected_status=ReviewStatus.VALIDATED,
            version_id=version_id,
            source_id=source_id,
            transition_fn=self._repository.mark_reviewed,
        )


class PublishCorpusUseCase:
    """Publish `reviewed` document versions (strictly blocking unreviewed ones)."""

    def __init__(self, *, repository: CorpusPublicationRepository) -> None:
        """Inject the publication repository port."""
        self._repository = repository

    def publish(
        self,
        *,
        version_id: int | None = None,
        source_id: str | None = None,
        retire_previous: bool = True,
    ) -> PublicationCommandResult:
        """Publish target `reviewed` document version(s) to `published`."""
        return _run_transition(
            action="publish",
            repository=self._repository,
            expected_status=ReviewStatus.REVIEWED,
            version_id=version_id,
            source_id=source_id,
            transition_fn=lambda vid: self._repository.publish_version(
                vid, retire_previous=retire_previous
            ),
        )
