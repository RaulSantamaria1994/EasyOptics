"""Unit tests for corpus review and publication commands (HU-002-07)."""

import io
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

import pytest

from easyoptics.application.ingestion import IngestCorpusUseCase
from easyoptics.application.publication import (
    PublishCorpusUseCase,
    ReviewCorpusUseCase,
)
from easyoptics.domain.publication import (
    TransitionFailureReason,
    TransitionOutcome,
    ValidatedVersionSummary,
)
from easyoptics.domain.validation import ReviewStatus
from easyoptics.presentation.cli import execute_cli


@dataclass
class _FakeVersionRecord:
    id: int
    source_id: str
    source_kind: str
    title: str
    language: str
    market: str | None
    sha256: str
    status: str
    chunk_statuses: list[str] = field(default_factory=lambda: ["validated"])
    validated_at: datetime | None = datetime(2026, 12, 7, 12, 0, tzinfo=UTC)
    reviewed_at: datetime | None = None
    published_at: datetime | None = None
    retired_at: datetime | None = None


class FakePublicationRepository:
    def __init__(self, records: list[_FakeVersionRecord]) -> None:
        self._records = {rec.id: rec for rec in records}

    def list_validated(
        self, source_id: str | None = None
    ) -> tuple[ValidatedVersionSummary, ...]:
        items = [
            ValidatedVersionSummary(
                document_version_id=rec.id,
                source_id=rec.source_id,
                source_kind=rec.source_kind,
                title=rec.title,
                language=rec.language,
                market=rec.market,
                sha256=rec.sha256,
                chunk_count=len(rec.chunk_statuses),
                validated_at=rec.validated_at,
            )
            for rec in sorted(self._records.values(), key=lambda r: r.id)
            if rec.status == ReviewStatus.VALIDATED.value
            and (source_id is None or rec.source_id == source_id)
        ]
        return tuple(items)

    def resolve_version_ids(
        self, source_id: str, expected_status: ReviewStatus
    ) -> tuple[int, ...]:
        return tuple(
            rec.id
            for rec in sorted(self._records.values(), key=lambda r: r.id)
            if rec.source_id == source_id and rec.status == expected_status.value
        )

    def mark_reviewed(self, document_version_id: int) -> TransitionOutcome:
        return self._transition(
            document_version_id,
            expected=ReviewStatus.VALIDATED,
            target=ReviewStatus.REVIEWED,
            retire_previous=False,
        )

    def publish_version(
        self, document_version_id: int, *, retire_previous: bool = True
    ) -> TransitionOutcome:
        return self._transition(
            document_version_id,
            expected=ReviewStatus.REVIEWED,
            target=ReviewStatus.PUBLISHED,
            retire_previous=retire_previous,
        )

    def _transition(
        self,
        document_version_id: int,
        *,
        expected: ReviewStatus,
        target: ReviewStatus,
        retire_previous: bool,
    ) -> TransitionOutcome:
        rec = self._records.get(document_version_id)
        if rec is None:
            return TransitionOutcome(
                document_version_id=document_version_id,
                source_id=None,
                previous_status=None,
                new_status=target.value,
                chunks_updated=0,
                failure_reason=TransitionFailureReason.NOT_FOUND,
                message=f"document_version {document_version_id} was not found",
            )
        if rec.status != expected.value:
            return TransitionOutcome(
                document_version_id=rec.id,
                source_id=rec.source_id,
                previous_status=rec.status,
                new_status=rec.status,
                chunks_updated=0,
                failure_reason=TransitionFailureReason.INVALID_STATUS,
                message=f"expected status '{expected.value}', got '{rec.status}'",
            )
        if not rec.chunk_statuses:
            return TransitionOutcome(
                document_version_id=rec.id,
                source_id=rec.source_id,
                previous_status=rec.status,
                new_status=rec.status,
                chunks_updated=0,
                failure_reason=TransitionFailureReason.NO_CHUNKS,
                message="document_version has no chunks",
            )
        if any(status != expected.value for status in rec.chunk_statuses):
            return TransitionOutcome(
                document_version_id=rec.id,
                source_id=rec.source_id,
                previous_status=rec.status,
                new_status=rec.status,
                chunks_updated=0,
                failure_reason=TransitionFailureReason.INCONSISTENT_CHUNKS,
                message="not all chunks match expected status",
            )

        previous = rec.status
        rec.status = target.value
        rec.chunk_statuses = [target.value for _ in rec.chunk_statuses]
        now = datetime(2026, 12, 7, 13, 0, tzinfo=UTC)
        if target is ReviewStatus.REVIEWED:
            rec.reviewed_at = now
        else:
            rec.published_at = now

        retired_ids: list[int] = []
        if target is ReviewStatus.PUBLISHED and retire_previous:
            for other in sorted(self._records.values(), key=lambda r: r.id):
                if (
                    other.source_id == rec.source_id
                    and other.id != rec.id
                    and other.status == ReviewStatus.PUBLISHED.value
                ):
                    other.status = ReviewStatus.RETIRED.value
                    other.chunk_statuses = [
                        ReviewStatus.RETIRED.value for _ in other.chunk_statuses
                    ]
                    other.retired_at = now
                    retired_ids.append(other.id)

        return TransitionOutcome(
            document_version_id=rec.id,
            source_id=rec.source_id,
            previous_status=previous,
            new_status=target.value,
            chunks_updated=len(rec.chunk_statuses),
            retired_previous_version_ids=tuple(retired_ids),
        )

    def record(self, version_id: int) -> _FakeVersionRecord:
        return self._records[version_id]


def _make_record(
    version_id: int,
    *,
    source_id: str = "doc-a",
    status: str = ReviewStatus.VALIDATED.value,
    chunk_statuses: list[str] | None = None,
) -> _FakeVersionRecord:
    return _FakeVersionRecord(
        id=version_id,
        source_id=source_id,
        source_kind="guideline",
        title=f"Title {source_id}",
        language="en",
        market=None,
        sha256="a" * 64,
        status=status,
        chunk_statuses=([status, status] if chunk_statuses is None else chunk_statuses),
    )


def _dummy_ingest_use_case() -> IngestCorpusUseCase:
    raise AssertionError("ingest use case should not be called")


def test_list_review_and_publish_full_lifecycle() -> None:
    repo = FakePublicationRepository(
        [
            _make_record(1, source_id="doc-a", status="staging"),
            _make_record(2, source_id="doc-a", status="validated"),
            _make_record(3, source_id="doc-b", status="validated"),
        ]
    )
    review = ReviewCorpusUseCase(repository=repo)
    publish = PublishCorpusUseCase(repository=repo)

    listed = review.list_validated()
    assert [v.document_version_id for v in listed.versions] == [2, 3]
    filtered = review.list_validated(source_id="doc-b")
    assert [v.document_version_id for v in filtered.versions] == [3]

    # Cannot publish before review.
    blocked = publish.publish(version_id=2)
    assert blocked.has_failures
    assert blocked.outcomes[0].failure_reason == "invalid_status"
    assert repo.record(2).status == "validated"

    # Approve review then publish.
    reviewed = review.approve(version_id=2)
    assert not reviewed.has_failures
    assert reviewed.updated_count == 1
    assert repo.record(2).status == "reviewed"
    assert repo.record(2).chunk_statuses == ["reviewed", "reviewed"]

    published = publish.publish(version_id=2)
    assert not published.has_failures
    assert published.updated_count == 1
    assert repo.record(2).status == "published"
    assert repo.record(2).chunk_statuses == ["published", "published"]


@pytest.mark.parametrize(
    "status",
    ["staging", "validated", "published", "retired"],
)
def test_publish_rejects_every_non_reviewed_status(status: str) -> None:
    repo = FakePublicationRepository([_make_record(10, status=status)])
    publish = PublishCorpusUseCase(repository=repo)

    result = publish.publish(version_id=10)

    assert result.has_failures
    assert result.updated_count == 0
    assert result.failed_count == 1
    assert result.outcomes[0].failure_reason == "invalid_status"
    assert repo.record(10).status == status


def test_publish_retires_previous_published_version_of_same_source() -> None:
    repo = FakePublicationRepository(
        [
            _make_record(1, source_id="doc-a", status="published"),
            _make_record(2, source_id="doc-a", status="reviewed"),
        ]
    )
    publish = PublishCorpusUseCase(repository=repo)

    result = publish.publish(source_id="doc-a")

    assert not result.has_failures
    assert result.outcomes[0].document_version_id == 2
    assert result.outcomes[0].retired_previous_version_ids == (1,)
    assert repo.record(1).status == "retired"
    assert repo.record(1).chunk_statuses == ["retired", "retired"]
    assert repo.record(2).status == "published"


def test_review_and_publish_validate_missing_targets_and_chunk_invariants() -> None:
    repo = FakePublicationRepository(
        [
            _make_record(1, status="validated", chunk_statuses=[]),
            _make_record(2, status="reviewed", chunk_statuses=["reviewed", "staging"]),
        ]
    )
    review = ReviewCorpusUseCase(repository=repo)
    publish = PublishCorpusUseCase(repository=repo)

    no_chunks = review.approve(version_id=1)
    assert no_chunks.has_failures
    assert no_chunks.outcomes[0].failure_reason == "no_chunks"

    inconsistent = publish.publish(version_id=2)
    assert inconsistent.has_failures
    assert inconsistent.outcomes[0].failure_reason == "inconsistent_chunks"

    not_found = publish.publish(version_id=999)
    assert not_found.has_failures
    assert not_found.outcomes[0].failure_reason == "not_found"

    missing_source = publish.publish(source_id="unknown")
    assert missing_source.has_failures
    assert missing_source.missing_source_id == "unknown"

    with pytest.raises(ValueError, match="exactly one"):
        review.approve()
    with pytest.raises(ValueError, match="exactly one"):
        publish.publish(version_id=1, source_id="doc-a")


def test_cli_review_and_publish_commands_and_guardrails() -> None:
    repo = FakePublicationRepository(
        [
            _make_record(1, source_id="doc-a", status="published"),
            _make_record(2, source_id="doc-a", status="validated"),
            _make_record(3, source_id="doc-b", status="staging"),
        ]
    )
    review_uc = ReviewCorpusUseCase(repository=repo)
    publish_uc = PublishCorpusUseCase(repository=repo)

    # List validated.
    list_out = io.StringIO()
    list_code = execute_cli(
        ["review", "--list"],
        ingest_use_case=_dummy_ingest_use_case,
        review_use_case=review_uc,
        publish_use_case=publish_uc,
        stdout=list_out,
        stderr=io.StringIO(),
    )
    assert list_code == 0
    assert "[validated] version=2 source=doc-a" in list_out.getvalue()
    assert "Total validated: 1" in list_out.getvalue()

    # Publishing unreviewed version 2 fails with exit code 1.
    fail_err = io.StringIO()
    fail_code = execute_cli(
        ["publish", "--version-id", "2"],
        ingest_use_case=_dummy_ingest_use_case,
        review_use_case=review_uc,
        publish_use_case=publish_uc,
        stdout=io.StringIO(),
        stderr=fail_err,
    )
    assert fail_code == 1
    assert "REJECTED [invalid_status] doc-a (version=2)" in fail_err.getvalue()

    # Approve via --source-id, then publish via --version-id.
    rev_out = io.StringIO()
    rev_code = execute_cli(
        ["review", "--source-id", "doc-a"],
        ingest_use_case=_dummy_ingest_use_case,
        review_use_case=review_uc,
        publish_use_case=publish_uc,
        stdout=rev_out,
        stderr=io.StringIO(),
    )
    assert rev_code == 0
    assert "[reviewed] doc-a (version=2, chunks=2)" in rev_out.getvalue()

    pub_out = io.StringIO()
    pub_code = execute_cli(
        ["publish", "--version-id", "2"],
        ingest_use_case=_dummy_ingest_use_case,
        review_use_case=review_uc,
        publish_use_case=publish_uc,
        stdout=pub_out,
        stderr=io.StringIO(),
    )
    assert pub_code == 0
    assert "[published] doc-a (version=2, chunks=2, retired_previous=[1])" in (
        pub_out.getvalue()
    )

    # Invalid flag combinations on review return exit code 2.
    bad_args_code = execute_cli(
        ["review"],
        ingest_use_case=_dummy_ingest_use_case,
        review_use_case=review_uc,
        publish_use_case=publish_uc,
        stdout=io.StringIO(),
        stderr=io.StringIO(),
    )
    assert bad_args_code == 2

    conflict_code = execute_cli(
        ["review", "--list", "--version-id", "2"],
        ingest_use_case=_dummy_ingest_use_case,
        review_use_case=review_uc,
        publish_use_case=publish_uc,
        stdout=io.StringIO(),
        stderr=io.StringIO(),
    )
    assert conflict_code == 2

    # Publishing staging version 3 via --source-id fails cleanly.
    unreviewed_err = io.StringIO()
    unreviewed_code = execute_cli(
        ["publish", "--source-id", "doc-b"],
        ingest_use_case=_dummy_ingest_use_case,
        review_use_case=review_uc,
        publish_use_case=publish_uc,
        stdout=io.StringIO(),
        stderr=unreviewed_err,
    )
    assert unreviewed_code == 1
    assert "no reviewed document_version found for source 'doc-b'" in (
        unreviewed_err.getvalue()
    )


def test_review_returns_2_when_not_configured(tmp_path: Any) -> None:
    code = execute_cli(
        ["review", "--list"],
        ingest_use_case=_dummy_ingest_use_case,
        stdout=io.StringIO(),
        stderr=io.StringIO(),
    )
    assert code == 2
