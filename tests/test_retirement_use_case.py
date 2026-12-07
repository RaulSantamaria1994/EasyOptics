"""Unit tests for source retirement and CMP-019 reporting (HU-002-08)."""

import io
from dataclasses import dataclass, field
from datetime import UTC, datetime

import pytest

from easyoptics.application.ingestion import IngestCorpusUseCase
from easyoptics.application.retirement import (
    NonCommercialReportUseCase,
    RetireSourceUseCase,
)
from easyoptics.domain.retirement import (
    NonCommercialPublishedSource,
    SourceRetirementOutcome,
)
from easyoptics.presentation.cli import execute_cli


@dataclass
class _FakeChunk:
    id: int
    status: str
    retired_at: datetime | None = None


@dataclass
class _FakeVersion:
    id: int
    status: str
    chunks: list[_FakeChunk] = field(default_factory=list)
    retired_at: datetime | None = None


@dataclass
class _FakeSource:
    id: str
    title: str
    license: str
    non_commercial: bool
    permission_ref: str | None = None
    versions: list[_FakeVersion] = field(default_factory=list)


class FakeRetirementRepository:
    def __init__(self, sources: list[_FakeSource]) -> None:
        self._sources = {src.id: src for src in sources}
        self._clock = 0

    def retire_source(self, source_id: str) -> SourceRetirementOutcome:
        src = self._sources.get(source_id)
        if src is None:
            return SourceRetirementOutcome(
                source_id=source_id,
                found=False,
                versions_retired=0,
                chunks_retired=0,
                already_retired_versions=0,
            )

        self._clock += 1
        now = datetime(2026, 12, 7, 14, self._clock, tzinfo=UTC)
        already_retired = sum(1 for v in src.versions if v.status == "retired")
        versions_retired = 0
        chunks_retired = 0
        for version in src.versions:
            if version.status != "retired":
                version.status = "retired"
                version.retired_at = now
                versions_retired += 1
            for chunk in version.chunks:
                if chunk.status != "retired":
                    chunk.status = "retired"
                    chunk.retired_at = now
                    chunks_retired += 1

        return SourceRetirementOutcome(
            source_id=source_id,
            found=True,
            versions_retired=versions_retired,
            chunks_retired=chunks_retired,
            already_retired_versions=already_retired,
        )

    def list_non_commercial_published(
        self,
    ) -> tuple[NonCommercialPublishedSource, ...]:
        items: list[NonCommercialPublishedSource] = []
        for source_id in sorted(self._sources):
            src = self._sources[source_id]
            if not src.non_commercial:
                continue
            pub_versions = [v for v in src.versions if v.status == "published"]
            if not pub_versions:
                continue
            pub_chunks = sum(
                1 for v in pub_versions for c in v.chunks if c.status == "published"
            )
            items.append(
                NonCommercialPublishedSource(
                    source_id=src.id,
                    title=src.title,
                    license=src.license,
                    permission_ref=src.permission_ref,
                    published_versions=len(pub_versions),
                    published_chunks=pub_chunks,
                )
            )
        return tuple(items)

    def source(self, source_id: str) -> _FakeSource:
        return self._sources[source_id]


def _dummy_ingest_use_case() -> IngestCorpusUseCase:
    raise AssertionError("ingest use case should not be called")


def test_retire_source_marks_all_active_versions_and_chunks_without_deleting() -> None:
    earlier = datetime(2026, 12, 6, 10, 0, tzinfo=UTC)
    repo = FakeRetirementRepository(
        [
            _FakeSource(
                id="nc-guide",
                title="NC Guide",
                license="CC-BY-NC-ND-4.0",
                non_commercial=True,
                versions=[
                    _FakeVersion(
                        id=1,
                        status="retired",
                        retired_at=earlier,
                        chunks=[_FakeChunk(10, status="retired", retired_at=earlier)],
                    ),
                    _FakeVersion(
                        id=2,
                        status="published",
                        chunks=[
                            _FakeChunk(20, status="published"),
                            _FakeChunk(21, status="published"),
                        ],
                    ),
                    _FakeVersion(
                        id=3,
                        status="staging",
                        chunks=[_FakeChunk(30, status="staging")],
                    ),
                ],
            )
        ]
    )
    use_case = RetireSourceUseCase(repository=repo)

    first = use_case.execute(source_id="nc-guide")
    assert first.found is True
    assert first.versions_retired == 2
    assert first.chunks_retired == 3
    assert first.already_retired_versions == 1

    src = repo.source("nc-guide")
    assert len(src.versions) == 3
    assert src.versions[0].retired_at == earlier
    assert all(v.status == "retired" and v.retired_at is not None for v in src.versions)
    assert all(
        c.status == "retired" and c.retired_at is not None
        for v in src.versions
        for c in v.chunks
    )

    # Repeating retire is idempotent and preserves existing retired_at timestamps.
    prev_v2_retired = src.versions[1].retired_at
    second = use_case.execute(source_id="nc-guide")
    assert second.found is True
    assert second.versions_retired == 0
    assert second.chunks_retired == 0
    assert second.already_retired_versions == 3
    assert src.versions[1].retired_at == prev_v2_retired


def test_retire_rejects_blank_or_missing_source() -> None:
    repo = FakeRetirementRepository([])
    use_case = RetireSourceUseCase(repository=repo)

    with pytest.raises(ValueError, match="must not be empty"):
        use_case.execute(source_id="   ")

    missing = use_case.execute(source_id="unknown")
    assert missing.found is False
    assert missing.versions_retired == 0


def test_non_commercial_report_lists_only_published_non_commercial_sources() -> None:
    repo = FakeRetirementRepository(
        [
            _FakeSource(
                id="nc-no-perm",
                title="NC No Permission",
                license="CC-BY-NC-ND-4.0",
                non_commercial=True,
                permission_ref=None,
                versions=[
                    _FakeVersion(
                        id=1,
                        status="published",
                        chunks=[_FakeChunk(1, status="published")],
                    )
                ],
            ),
            _FakeSource(
                id="nc-with-perm",
                title="NC With Permission",
                license="CC-BY-NC-4.0",
                non_commercial=True,
                permission_ref="PERM-2026-01",
                versions=[
                    _FakeVersion(
                        id=2,
                        status="published",
                        chunks=[
                            _FakeChunk(2, status="published"),
                            _FakeChunk(3, status="published"),
                        ],
                    )
                ],
            ),
            _FakeSource(
                id="nc-retired",
                title="NC Retired",
                license="CC-BY-NC-ND-4.0",
                non_commercial=True,
                versions=[
                    _FakeVersion(
                        id=4,
                        status="retired",
                        chunks=[_FakeChunk(4, status="retired")],
                    )
                ],
            ),
            _FakeSource(
                id="nc-staging",
                title="NC Staging",
                license="CC-BY-NC-ND-4.0",
                non_commercial=True,
                versions=[
                    _FakeVersion(
                        id=5,
                        status="staging",
                        chunks=[_FakeChunk(5, status="staging")],
                    )
                ],
            ),
            _FakeSource(
                id="comm-pub",
                title="Commercial Allowed",
                license="CC-BY-4.0",
                non_commercial=False,
                versions=[
                    _FakeVersion(
                        id=6,
                        status="published",
                        chunks=[_FakeChunk(6, status="published")],
                    )
                ],
            ),
        ]
    )
    report = NonCommercialReportUseCase(repository=repo).execute()

    assert report.total_count == 2
    assert report.with_permission_count == 1
    assert report.without_permission_count == 1
    assert [item.source_id for item in report.sources] == [
        "nc-no-perm",
        "nc-with-perm",
    ]
    assert report.sources[0].has_permission is False
    assert report.sources[1].has_permission is True
    assert report.sources[1].permission_ref == "PERM-2026-01"


def test_cli_retire_and_non_commercial_commands() -> None:
    repo = FakeRetirementRepository(
        [
            _FakeSource(
                id="nc-1",
                title="NC One",
                license="CC-BY-NC-ND-4.0",
                non_commercial=True,
                permission_ref=None,
                versions=[
                    _FakeVersion(
                        id=1,
                        status="published",
                        chunks=[_FakeChunk(1, status="published")],
                    )
                ],
            ),
            _FakeSource(
                id="nc-2",
                title="NC Two",
                license="CC-BY-NC-4.0",
                non_commercial=True,
                permission_ref="PERM-42",
                versions=[
                    _FakeVersion(
                        id=2,
                        status="published",
                        chunks=[_FakeChunk(2, status="published")],
                    )
                ],
            ),
        ]
    )
    retire_uc = RetireSourceUseCase(repository=repo)
    report_uc = NonCommercialReportUseCase(repository=repo)

    nc_out = io.StringIO()
    nc_code = execute_cli(
        ["non-commercial"],
        ingest_use_case=_dummy_ingest_use_case,
        retire_use_case=retire_uc,
        non_commercial_use_case=report_uc,
        stdout=nc_out,
        stderr=io.StringIO(),
    )
    assert nc_code == 0
    assert "[non-commercial] nc-1 (license=CC-BY-NC-ND-4.0, permission_ref=no" in (
        nc_out.getvalue()
    )
    assert (
        "[non-commercial] nc-2 (license=CC-BY-NC-4.0, permission_ref=yes (PERM-42)"
        in nc_out.getvalue()
    )
    assert (
        "Summary (non-commercial): total=2, with_permission=1, without_permission=1"
        in nc_out.getvalue()
    )

    ret_out = io.StringIO()
    ret_code = execute_cli(
        ["retire", "--source-id", "nc-1"],
        ingest_use_case=_dummy_ingest_use_case,
        retire_use_case=retire_uc,
        non_commercial_use_case=report_uc,
        stdout=ret_out,
        stderr=io.StringIO(),
    )
    assert ret_code == 0
    assert (
        "[retired] nc-1 (versions_retired=1, chunks_retired=1, "
        "already_retired_versions=0)" in ret_out.getvalue()
    )

    nc_after_out = io.StringIO()
    execute_cli(
        ["non-commercial"],
        ingest_use_case=_dummy_ingest_use_case,
        retire_use_case=retire_uc,
        non_commercial_use_case=report_uc,
        stdout=nc_after_out,
        stderr=io.StringIO(),
    )
    assert (
        "Summary (non-commercial): total=1, with_permission=1, without_permission=0"
        in nc_after_out.getvalue()
    )

    missing_err = io.StringIO()
    missing_code = execute_cli(
        ["retire", "--source-id", "does-not-exist"],
        ingest_use_case=_dummy_ingest_use_case,
        retire_use_case=retire_uc,
        non_commercial_use_case=report_uc,
        stdout=io.StringIO(),
        stderr=missing_err,
    )
    assert missing_code == 1
    assert "source 'does-not-exist' was not found" in missing_err.getvalue()


def test_retire_and_non_commercial_return_2_when_not_configured() -> None:
    assert (
        execute_cli(
            ["retire", "--source-id", "x"],
            ingest_use_case=_dummy_ingest_use_case,
            stdout=io.StringIO(),
            stderr=io.StringIO(),
        )
        == 2
    )
    assert (
        execute_cli(
            ["non-commercial"],
            ingest_use_case=_dummy_ingest_use_case,
            stdout=io.StringIO(),
            stderr=io.StringIO(),
        )
        == 2
    )
