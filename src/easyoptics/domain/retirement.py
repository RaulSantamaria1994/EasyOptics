"""Domain types and port for source retirement and CMP-019 reporting (HU-002-08)."""

from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True, slots=True)
class SourceRetirementOutcome:
    """Result of retiring a source without deleting historical records."""

    source_id: str
    found: bool
    versions_retired: int
    chunks_retired: int
    already_retired_versions: int


@dataclass(frozen=True, slots=True)
class NonCommercialPublishedSource:
    """Published source marked `non_commercial: true` (CMP-019)."""

    source_id: str
    title: str
    license: str
    permission_ref: str | None
    published_versions: int
    published_chunks: int

    @property
    def has_permission(self) -> bool:
        """Return True when a permission reference is recorded for this source."""
        return bool(self.permission_ref and self.permission_ref.strip())


class CorpusRetirementRepository(Protocol):
    """Persistence port for non-destructive source retirement and CMP-019 reports."""

    def retire_source(self, source_id: str) -> SourceRetirementOutcome:
        """Mark all non-retired versions and chunks of `source_id` as `retired`."""
        ...

    def list_non_commercial_published(
        self,
    ) -> tuple[NonCommercialPublishedSource, ...]:
        """List `non_commercial=True` sources that currently have published content."""
        ...
