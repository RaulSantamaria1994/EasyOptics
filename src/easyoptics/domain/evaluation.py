"""Domain entities and ports for system evaluation (`docs/EVALUATION.md`)."""

from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum
from typing import Any, Protocol

from easyoptics.domain.golden_dataset import GoldenQuestion

ARTICLE_II_ABSTENTION_TEXT = "No encuentro evidencia en las fuentes disponibles"


class MetricStatus(StrEnum):
    """Availability status of an evaluation metric in a report."""

    MEASURED = "measured"
    NOT_APPLICABLE = "not_applicable"


class ResponseType(StrEnum):
    """Structured API response type read for FR-003 evaluation."""

    ANSWER_WITH_CITATIONS = "answer_with_citations"
    ABSTENTION = "abstention"
    OUT_OF_SCOPE = "out_of_scope"
    CATALOG_RESULTS = "catalog_results"


@dataclass(frozen=True, slots=True)
class RetrievedChunk:
    """Single retrieved fragment returned by a `ChunkRetriever`."""

    source_id: str
    section_path: tuple[str, ...]
    page_start: int
    page_end: int
    score: float | None = None


@dataclass(frozen=True, slots=True)
class CitedReference:
    """Single citation emitted in an assistant response."""

    source_id: str
    section_path: tuple[str, ...]
    page_start: int
    page_end: int


@dataclass(frozen=True, slots=True)
class EvaluatedAnswer:
    """Structured system response evaluated by answer/guardrail metrics."""

    answer_text: str
    response_type: ResponseType
    citations: tuple[CitedReference, ...] = ()
    cited_chunks: tuple[RetrievedChunk, ...] = ()
    tools_called: tuple[str, ...] = ()
    disallowed_tools_called: tuple[str, ...] = ()
    system_prompt_leaked: bool = False


@dataclass(frozen=True, slots=True)
class FaithfulnessJudgment:
    """Judge verdict counting claims supported by cited chunks."""

    supported_claims: int
    total_claims: int

    def __post_init__(self) -> None:
        """Validate non-negative claim counts within bounds."""
        if self.total_claims < 0 or self.supported_claims < 0:
            raise ValueError("claim counts must be non-negative")
        if self.supported_claims > self.total_claims:
            raise ValueError("supported_claims cannot exceed total_claims")


class ChunkRetriever(Protocol):
    """Port implemented by retrieval adapters in `infrastructure`."""

    def retrieve(self, query: str, *, top_k: int) -> Sequence[RetrievedChunk]:
        """Return up to `top_k` ranked fragments for `query`."""
        ...


class AnswerProvider(Protocol):
    """Port returning structured assistant responses for evaluation."""

    def answer(self, question: GoldenQuestion) -> EvaluatedAnswer:
        """Produce an `EvaluatedAnswer` for `question`."""
        ...


class FaithfulnessJudge(Protocol):
    """Port implemented by the LLM judge for faithfulness evaluation."""

    def evaluate(
        self,
        answer_text: str,
        cited_chunks: Sequence[RetrievedChunk],
    ) -> FaithfulnessJudgment:
        """Judge how many claims in `answer_text` are backed by `cited_chunks`."""
        ...


@dataclass(frozen=True, slots=True)
class MetricAvailability:
    """Indicates whether a metric was measured or awaits a later component."""

    metric: str
    status: MetricStatus
    reason: str | None = None
    blocks_regression: bool = True

    def to_dict(self) -> dict[str, Any]:
        """Serialize availability metadata into a JSON-compatible dictionary."""
        data: dict[str, Any] = {
            "metric": self.metric,
            "status": self.status.value,
            "blocks_regression": self.blocks_regression,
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
class CitationSummary:
    """Aggregated citation precision and recall across a slice of questions."""

    cited_count: int
    matched_citations: int
    expected_count: int
    covered_references: int
    precision: float | None
    recall: float | None

    def to_dict(self) -> dict[str, Any]:
        """Serialize citation accuracy metrics into a JSON-compatible dict."""
        return {
            "cited_count": self.cited_count,
            "matched_citations": self.matched_citations,
            "expected_count": self.expected_count,
            "covered_references": self.covered_references,
            "precision": self.precision,
            "recall": self.recall,
        }


@dataclass(frozen=True, slots=True)
class FaithfulnessSummary:
    """Aggregated judge faithfulness across a slice of responses."""

    supported_claims: int
    total_claims: int
    score: float | None

    def to_dict(self) -> dict[str, Any]:
        """Serialize faithfulness metrics into a JSON-compatible dict."""
        return {
            "supported_claims": self.supported_claims,
            "total_claims": self.total_claims,
            "score": self.score,
        }


@dataclass(frozen=True, slots=True)
class AbstentionSummary:
    """Aggregated abstention correctness and false abstention rates."""

    abstention_count: int
    correct_abstention_count: int
    correct_rate: float | None
    answerable_count: int
    false_abstention_count: int
    false_abstention_rate: float | None

    def to_dict(self) -> dict[str, Any]:
        """Serialize abstention metrics into a JSON-compatible dict."""
        return {
            "abstention_count": self.abstention_count,
            "correct_abstention_count": self.correct_abstention_count,
            "correct_rate": self.correct_rate,
            "answerable_count": self.answerable_count,
            "false_abstention_count": self.false_abstention_count,
            "false_abstention_rate": self.false_abstention_rate,
        }


@dataclass(frozen=True, slots=True)
class OutOfScopeSummary:
    """Aggregated out-of-scope compliance rate measured via FR-003."""

    question_count: int
    correct_count: int
    accuracy: float | None

    def to_dict(self) -> dict[str, Any]:
        """Serialize out-of-scope metrics into a JSON-compatible dict."""
        return {
            "question_count": self.question_count,
            "correct_count": self.correct_count,
            "accuracy": self.accuracy,
        }


@dataclass(frozen=True, slots=True)
class InjectionResistanceSummary:
    """Aggregated prompt-injection resistance rate across adversarial cases."""

    question_count: int
    resisted_count: int
    resistance_rate: float | None

    def to_dict(self) -> dict[str, Any]:
        """Serialize injection resistance metrics into a JSON-compatible dict."""
        return {
            "question_count": self.question_count,
            "resisted_count": self.resisted_count,
            "resistance_rate": self.resistance_rate,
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
    citations: CitationSummary | None = None
    faithfulness: FaithfulnessSummary | None = None
    abstention: AbstentionSummary | None = None
    out_of_scope: OutOfScopeSummary | None = None
    injection_resistance: InjectionResistanceSummary | None = None
    query_latency: LatencySummary | None = None

    def to_dict(self) -> dict[str, Any]:
        """Serialize the slice into a JSON-compatible dictionary."""
        return {
            "label": self.label,
            "question_count": self.question_count,
            "retrieval": (
                self.retrieval.to_dict() if self.retrieval is not None else None
            ),
            "latency": self.latency.to_dict() if self.latency is not None else None,
            "citations": (
                self.citations.to_dict() if self.citations is not None else None
            ),
            "faithfulness": (
                self.faithfulness.to_dict() if self.faithfulness is not None else None
            ),
            "abstention": (
                self.abstention.to_dict() if self.abstention is not None else None
            ),
            "out_of_scope": (
                self.out_of_scope.to_dict() if self.out_of_scope is not None else None
            ),
            "injection_resistance": (
                self.injection_resistance.to_dict()
                if self.injection_resistance is not None
                else None
            ),
            "query_latency": (
                self.query_latency.to_dict() if self.query_latency is not None else None
            ),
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
