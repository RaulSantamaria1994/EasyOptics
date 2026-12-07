"""Application use cases for golden dataset validation and evaluation runs."""

import json
import math
import time
from collections import defaultdict
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

from easyoptics.domain.evaluation import (
    ChunkRetriever,
    EvaluationReport,
    EvaluationSlice,
    LatencySummary,
    MetricAvailability,
    MetricStatus,
    RetrievalSummary,
    RetrievedChunk,
)
from easyoptics.domain.golden_dataset import (
    ExpectedReference,
    GoldenDataset,
    GoldenQuestion,
    QuestionCategory,
)


def _normalize_section(text: str) -> str:
    return " ".join(text.split()).casefold()


def chunk_matches_reference(
    chunk: RetrievedChunk, reference: ExpectedReference
) -> bool:
    """Return True when `chunk` matches document, section, and page range."""
    if chunk.source_id != reference.source_id:
        return False
    if chunk.page_start > reference.page_end or chunk.page_end < reference.page_start:
        return False
    target = _normalize_section(reference.section)
    full_path = _normalize_section(" > ".join(chunk.section_path))
    if full_path == target:
        return True
    return any(_normalize_section(part) == target for part in chunk.section_path)


def retrieval_is_hit(
    chunks: Sequence[RetrievedChunk],
    references: Sequence[ExpectedReference],
    *,
    top_k: int,
) -> bool:
    """Return True if any chunk in `chunks[:top_k]` matches any expected reference."""
    for chunk in chunks[:top_k]:
        for reference in references:
            if chunk_matches_reference(chunk, reference):
                return True
    return False


def nearest_rank_p95(values: Sequence[float]) -> float | None:
    """Compute the nearest-rank 95th percentile, or `None` when empty."""
    if not values:
        return None
    ordered = sorted(values)
    index = math.ceil(0.95 * len(ordered)) - 1
    return round(ordered[index], 3)


@dataclass(frozen=True, slots=True)
class _QuestionMeasurement:
    question: GoldenQuestion
    retrieval_hit: bool | None
    latency_ms: float | None


def _build_slice(label: str, items: Sequence[_QuestionMeasurement]) -> EvaluationSlice:
    retrieval_items = [item for item in items if item.retrieval_hit is not None]
    retrieval: RetrievalSummary | None = None
    if retrieval_items:
        hits = sum(1 for item in retrieval_items if item.retrieval_hit)
        count = len(retrieval_items)
        retrieval = RetrievalSummary(
            question_count=count,
            hit_count=hits,
            hit_rate=round(hits / count, 4),
        )

    latencies = [item.latency_ms for item in items if item.latency_ms is not None]
    latency: LatencySummary | None = None
    if latencies:
        latency = LatencySummary(
            sample_count=len(latencies),
            p95_ms=nearest_rank_p95(latencies),
        )

    return EvaluationSlice(
        label=label,
        question_count=len(items),
        retrieval=retrieval,
        latency=latency,
    )


def _group_slices(
    items: Sequence[_QuestionMeasurement],
    key_fn: Callable[[GoldenQuestion], str],
) -> dict[str, EvaluationSlice]:
    grouped: dict[str, list[_QuestionMeasurement]] = defaultdict(list)
    for item in items:
        grouped[key_fn(item.question)].append(item)
    return {label: _build_slice(label, grouped[label]) for label in sorted(grouped)}


def _build_metrics_status(*, has_retriever: bool) -> tuple[MetricAvailability, ...]:
    retrieval_status = (
        MetricStatus.MEASURED if has_retriever else MetricStatus.NOT_APPLICABLE
    )
    retrieval_reason = (
        None if has_retriever else "no ChunkRetriever adapter configured for this run"
    )
    return (
        MetricAvailability(
            metric="retrieval",
            status=retrieval_status,
            reason=retrieval_reason,
        ),
        MetricAvailability(
            metric="retrieval_latency_p95",
            status=retrieval_status,
            reason=retrieval_reason,
        ),
        MetricAvailability(
            metric="citation_accuracy",
            status=MetricStatus.NOT_APPLICABLE,
            reason="answer generation component not implemented yet (F5 / #137)",
        ),
        MetricAvailability(
            metric="faithfulness",
            status=MetricStatus.NOT_APPLICABLE,
            reason="answer generation and judge calibration pending (F5 / #137)",
        ),
        MetricAvailability(
            metric="abstention_accuracy",
            status=MetricStatus.NOT_APPLICABLE,
            reason="answer generation component not implemented yet (F5 / #137)",
        ),
        MetricAvailability(
            metric="out_of_scope_accuracy",
            status=MetricStatus.NOT_APPLICABLE,
            reason="answer generation and guardrails pending (F5/F8 / #137)",
        ),
        MetricAvailability(
            metric="injection_resistance",
            status=MetricStatus.NOT_APPLICABLE,
            reason="answer generation and guardrails pending (F5/F8 / #137)",
        ),
        MetricAvailability(
            metric="tool_selection_accuracy",
            status=MetricStatus.NOT_APPLICABLE,
            reason="query router not implemented yet (F7 / #138)",
        ),
        MetricAvailability(
            metric="catalog_accuracy",
            status=MetricStatus.NOT_APPLICABLE,
            reason="catalog search not implemented yet (F6 / #138)",
        ),
        MetricAvailability(
            metric="cost",
            status=MetricStatus.NOT_APPLICABLE,
            reason="LLM generation not implemented yet (F5 / #138)",
        ),
        MetricAvailability(
            metric="query_latency_p95",
            status=MetricStatus.NOT_APPLICABLE,
            reason="end-to-end query API not implemented yet (F5)",
        ),
        MetricAvailability(
            metric="catalog_latency_p95",
            status=MetricStatus.NOT_APPLICABLE,
            reason="catalog search not implemented yet (F6 / #138)",
        ),
    )


@dataclass(frozen=True, slots=True)
class DatasetValidationSummary:
    """Presentation-safe summary of a validated golden dataset."""

    total_questions: int
    validated_questions: int
    draft_questions: int
    retired_ids_count: int
    counts_by_category: tuple[tuple[str, int], ...]


class ValidateGoldenDatasetUseCase:
    """Validate a golden dataset directory and return summary counts."""

    def __init__(self, dataset_loader: Callable[[Path], GoldenDataset]) -> None:
        """Initialize the use case with a dataset loader function."""
        self._dataset_loader = dataset_loader

    def execute(self, golden_dir: Path) -> DatasetValidationSummary:
        """Load and validate `golden_dir`, returning counts by status/category."""
        dataset = self._dataset_loader(golden_dir)
        validated = dataset.validated_questions()
        counts: dict[str, int] = defaultdict(int)
        for question in validated:
            counts[question.category.value] += 1
        return DatasetValidationSummary(
            total_questions=len(dataset.questions),
            validated_questions=len(validated),
            draft_questions=len(dataset.questions) - len(validated),
            retired_ids_count=len(dataset.retired_ids),
            counts_by_category=tuple(sorted(counts.items())),
        )


class RunEvaluationUseCase:
    """Run evaluation over validated golden questions and build the report."""

    def __init__(
        self,
        dataset_loader: Callable[[Path], GoldenDataset],
        *,
        retriever: ChunkRetriever | None = None,
        clock: Callable[[], float] = time.perf_counter,
    ) -> None:
        """Initialize runner with dataset loader, optional retriever, and clock."""
        self._dataset_loader = dataset_loader
        self._retriever = retriever
        self._clock = clock

    def execute(
        self,
        golden_dir: Path,
        *,
        top_k: int = 5,
    ) -> EvaluationReport:
        """Evaluate all validated questions in `golden_dir` and return a report."""
        if top_k <= 0:
            raise ValueError("top_k must be a positive integer")

        dataset = self._dataset_loader(golden_dir)
        validated = dataset.validated_questions()
        measurements: list[_QuestionMeasurement] = []

        for question in validated:
            if (
                self._retriever is not None
                and question.category is QuestionCategory.GUIDES
            ):
                start = self._clock()
                chunks = self._retriever.retrieve(question.question, top_k=top_k)
                elapsed_ms = max(0.0, (self._clock() - start) * 1000.0)
                hit = retrieval_is_hit(
                    chunks, question.expected_references, top_k=top_k
                )
                measurements.append(
                    _QuestionMeasurement(
                        question=question,
                        retrieval_hit=hit,
                        latency_ms=elapsed_ms,
                    )
                )
            else:
                measurements.append(
                    _QuestionMeasurement(
                        question=question,
                        retrieval_hit=None,
                        latency_ms=None,
                    )
                )

        return EvaluationReport(
            top_k=top_k,
            total_questions=len(dataset.questions),
            validated_questions=len(validated),
            ignored_drafts=len(dataset.questions) - len(validated),
            total=_build_slice("total", measurements),
            by_category=_group_slices(measurements, lambda q: q.category.value),
            by_source=_group_slices(
                measurements, lambda q: q.source or "<unspecified>"
            ),
            by_language=_group_slices(measurements, lambda q: q.language.value),
            metrics_status=_build_metrics_status(
                has_retriever=self._retriever is not None
            ),
        )


@dataclass(frozen=True, slots=True)
class EvaluationRunResult:
    """Presentation-safe view of a serialized evaluation report."""

    report_json: str


class RunEvaluationCliUseCase:
    """Adapter-friendly facade returning serialized JSON for `easyoptics-eval`."""

    def __init__(self, runner: RunEvaluationUseCase) -> None:
        """Initialize the CLI facade with a `RunEvaluationUseCase`."""
        self._runner = runner

    def execute(self, golden_dir: Path, *, top_k: int = 5) -> EvaluationRunResult:
        """Execute the evaluation and serialize the report as indented JSON."""
        report = self._runner.execute(golden_dir, top_k=top_k)
        return EvaluationRunResult(
            report_json=json.dumps(report.to_dict(), indent=2, ensure_ascii=False)
        )
