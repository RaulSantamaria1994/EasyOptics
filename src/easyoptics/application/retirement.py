"""Application use cases for source retirement and CMP-019 reporting."""

from dataclasses import dataclass

from easyoptics.domain.retirement import CorpusRetirementRepository


@dataclass(frozen=True, slots=True)
class RetireCommandResult:
    """Presentation-safe outcome of retiring a corpus source."""

    source_id: str
    found: bool
    versions_retired: int
    chunks_retired: int
    already_retired_versions: int


@dataclass(frozen=True, slots=True)
class NonCommercialSourceView:
    """Presentation-safe view of a published non-commercial source."""

    source_id: str
    title: str
    license: str
    permission_ref: str | None
    has_permission: bool
    published_versions: int
    published_chunks: int


@dataclass(frozen=True, slots=True)
class NonCommercialReportResult:
    """Presentation-safe CMP-019 report of published non-commercial sources."""

    sources: tuple[NonCommercialSourceView, ...]

    @property
    def total_count(self) -> int:
        """Total number of published non-commercial sources."""
        return len(self.sources)

    @property
    def with_permission_count(self) -> int:
        """Number of published non-commercial sources with `permission_ref`."""
        return sum(1 for item in self.sources if item.has_permission)

    @property
    def without_permission_count(self) -> int:
        """Number of published non-commercial sources missing `permission_ref`."""
        return sum(1 for item in self.sources if not item.has_permission)


class RetireSourceUseCase:
    """Retire a source non-destructively across its versions and chunks."""

    def __init__(self, *, repository: CorpusRetirementRepository) -> None:
        """Inject the retirement repository port."""
        self._repository = repository

    def execute(self, *, source_id: str) -> RetireCommandResult:
        """Mark all non-retired versions and chunks of `source_id` as `retired`."""
        normalized = source_id.strip()
        if not normalized:
            raise ValueError("source_id must not be empty")
        outcome = self._repository.retire_source(normalized)
        return RetireCommandResult(
            source_id=outcome.source_id,
            found=outcome.found,
            versions_retired=outcome.versions_retired,
            chunks_retired=outcome.chunks_retired,
            already_retired_versions=outcome.already_retired_versions,
        )


class NonCommercialReportUseCase:
    """List `non_commercial: true` sources with published content (CMP-019)."""

    def __init__(self, *, repository: CorpusRetirementRepository) -> None:
        """Inject the retirement repository port."""
        self._repository = repository

    def execute(self) -> NonCommercialReportResult:
        """Return all published non-commercial sources and their permission status."""
        items = self._repository.list_non_commercial_published()
        return NonCommercialReportResult(
            sources=tuple(
                NonCommercialSourceView(
                    source_id=item.source_id,
                    title=item.title,
                    license=item.license,
                    permission_ref=item.permission_ref,
                    has_permission=item.has_permission,
                    published_versions=item.published_versions,
                    published_chunks=item.published_chunks,
                )
                for item in items
            )
        )
