"""Domain entities and ports for system evaluation (`docs/EVALUATION.md`)."""

from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum
from typing import Any, Protocol


class MetricStatus(StrEnum):
    """Availability status of an evaluation metric in a report."""

    MEASURED = "measured"
    NOT_APPLICABLE = "not_applicable"


@dataclass(frozen=True, slots=True)
class RetrievedChunk:
    """Single retrieved fragment returned by a `ChunkRetriever`."""

    source_id: str
    section_path: tuple[str, ...]
    page_start: int
    page_end: int
    score: float | None = None


class ChunkRetriever(Protocol):
    """Port implemented by retrieval adapters in `infrastructure`."""

    def retrieve(self, query: str, *, top_k: int) -> Sequence[RetrievedChunk]:
        """Return up to `top_k` ranked fragments for `query`."""
        ...


@dataclass(frozen=True, slots=True)
class MetricAvailability:
    """Indicates whether a metric was measured or awaits a later component."""

    metric: str
    status: MetricStatus
    reason: str | None = None

    def to_dict(self) -> dict[str, Any]:
        """Serialize availability metadata into a JSON-compatible dictionary."""
        data: dict[str, Any] = {
            "metric": self.metric,
            "status": self.status.value,
        }
        if self.reason is not None:
            data["reason"] = self.reason
        return data


@dataclass(frozen=True, slots=True)
class RetrievalSummary:
    """Aggregated retrieval hit@k results for a slice of questions."""

    question_count: int
    hit_count: int
    hit_rate: float | None

    def to_dict(self) -> dict[str, Any]:
        """Serialize retrieval metrics into a JSON-compatible dictionary."""
        return {
            "question_count": self.question_count,
            "hit_count": self.hit_count,
            "hit_rate": self.hit_rate,
        }


@dataclass(frozen=True, slots=True)
class LatencySummary:
    """Aggregated p95 latency in milliseconds for a slice of queries."""

    sample_count: int
    p95_ms: float | None

    def to_dict(self) -> dict[str, Any]:
        """Serialize latency metrics into a JSON-compatible dictionary."""
        return {
            "sample_count": self.sample_count,
            "p95_ms": self.p95_ms,
        }


@dataclass(frozen=True, slots=True)
class EvaluationSlice:
    """Metrics aggregated for a slice (total, category, source, or language)."""

    label: str
    question_count: int
    retrieval: RetrievalSummary | None
    latency: LatencySummary | None

    def to_dict(self) -> dict[str, Any]:
        """Serialize the slice into a JSON-compatible dictionary."""
        return {
            "label": self.label,
            "question_count": self.question_count,
            "retrieval": (
                self.retrieval.to_dict() if self.retrieval is not None else None
            ),
            "latency": self.latency.to_dict() if self.latency is not None else None,
        }


@dataclass(frozen=True, slots=True)
class EvaluationReport:
    """Complete evaluation report across total, category, source, and language."""

    top_k: int
    total_questions: int
    validated_questions: int
    ignored_drafts: int
    total: EvaluationSlice
    by_category: dict[str, EvaluationSlice]
    by_source: dict[str, EvaluationSlice]
    by_language: dict[str, EvaluationSlice]
    metrics_status: tuple[MetricAvailability, ...]

    def to_dict(self) -> dict[str, Any]:
        """Serialize the full report into a JSON-compatible dictionary."""
        return {
            "top_k": self.top_k,
            "total_questions": self.total_questions,
            "validated_questions": self.validated_questions,
            "ignored_drafts": self.ignored_drafts,
            "total": self.total.to_dict(),
            "by_category": {k: v.to_dict() for k, v in self.by_category.items()},
            "by_source": {k: v.to_dict() for k, v in self.by_source.items()},
            "by_language": {k: v.to_dict() for k, v in self.by_language.items()},
            "metrics_status": [m.to_dict() for m in self.metrics_status],
        }
