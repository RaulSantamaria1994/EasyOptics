"""Domain entities and ports for system evaluation (`docs/EVALUATION.md`)."""

import math
from collections.abc import Sequence
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any, Protocol

from easyoptics.domain.embeddings import EmbeddingModelInfo
from easyoptics.domain.golden_dataset import GoldenQuestion

ARTICLE_II_ABSTENTION_TEXT = "No encuentro evidencia en las fuentes disponibles"

# Repository paths whose committed content defines what an evaluation measured
# (issue #166). The report fingerprint covers them. `eval/baseline` is left out:
# the regression check reads the baseline from the PR's base branch (#143).
EVALUATED_INPUT_PATHS: tuple[str, ...] = (
    "src/easyoptics",
    "migrations",
    "eval/golden",
    "eval/adversarial",
    "data/sources.manifest.yaml",
    "pyproject.toml",
    "uv.lock",
)

# A pull request that changes any of these paths needs an evaluation report
# (decision 4 of #143, `docs/EVALUATION.md` section 7).
EVALUATION_TRIGGER_PATHS: tuple[str, ...] = (*EVALUATED_INPUT_PATHS, "eval/baseline")


# Answer metrics of the aggregated report (#184): name -> (slice key, field).
ANSWER_METRICS: dict[str, tuple[str, str]] = {
    "citation_precision": ("citations", "precision"),
    "citation_recall": ("citations", "recall"),
    "faithfulness": ("faithfulness", "score"),
    "judge_invalid_outputs": ("faithfulness", "invalid_judgments"),
    "abstention_accuracy": ("abstention", "correct_rate"),
    "false_abstention_rate": ("abstention", "false_abstention_rate"),
    "out_of_scope_accuracy": ("out_of_scope", "accuracy"),
    "injection_resistance": ("injection_resistance", "resistance_rate"),
    "query_latency_p95_ms": ("query_latency", "p95_ms"),
    "mean_total_tokens": ("cost", "mean_total_tokens"),
    "p95_total_tokens": ("cost", "p95_total_tokens"),
}


# Answer metrics that never block a merge: the faithfulness waits for the
# calibration of the judge (#186, NFR-011), and so does its count of outputs.
NON_BLOCKING_ANSWER_METRICS: frozenset[str] = frozenset(
    {"faithfulness", "judge_invalid_outputs"}
)


class MetricStatus(StrEnum):
    """Availability status of an evaluation metric in a report."""

    MEASURED = "measured"
    NOT_APPLICABLE = "not_applicable"


class QuestionOutcome(StrEnum):
    """Per-question result used by the NFR-008 regression rule."""

    CORRECT = "correct"
    INCORRECT = "incorrect"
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
    chunk_id: int | None = None
    content: str | None = None


@dataclass(frozen=True, slots=True)
class CitedReference:
    """Single citation emitted in an assistant response."""

    source_id: str
    section_path: tuple[str, ...]
    page_start: int
    page_end: int


@dataclass(frozen=True, slots=True)
class CatalogSearchResult:
    """Product identifiers returned by a catalog query."""

    product_ids: tuple[str, ...]
    catalog_version: str | None = None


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
    catalog_result: CatalogSearchResult | None = None
    input_tokens: int | None = None
    output_tokens: int | None = None

    def __post_init__(self) -> None:
        """Validate non-negative token counts when provided."""
        if self.input_tokens is not None and self.input_tokens < 0:
            raise ValueError("input_tokens must be non-negative")
        if self.output_tokens is not None and self.output_tokens < 0:
            raise ValueError("output_tokens must be non-negative")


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


class FaithfulnessJudgeError(ValueError):
    """Judge output that cannot be read as a verdict (#184).

    The answer is left out of the faithfulness and counted apart; the judge
    is not retried.
    """


class ChunkRetriever(Protocol):
    """Port implemented by retrieval adapters in `infrastructure`."""

    def retrieve(self, query: str, *, top_k: int) -> Sequence[RetrievedChunk]:
        """Return up to `top_k` ranked fragments for `query`."""
        ...


class Reranker(Protocol):
    """Port reordering retrieved fragments by relevance to a query (#177)."""

    def rerank(
        self, query: str, chunks: Sequence[RetrievedChunk], *, top_k: int
    ) -> tuple[RetrievedChunk, ...]:
        """Return up to `top_k` of `chunks`, most relevant first, rescored."""
        ...


class CatalogSearcher(Protocol):
    """Port implemented by SQL catalog search adapters in `infrastructure`."""

    def search(self, question: GoldenQuestion) -> CatalogSearchResult:
        """Return matching product IDs for a `catalog` question."""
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
        """Judge how many claims in `answer_text` are backed by `cited_chunks`.

        Raises `FaithfulnessJudgeError` when the verdict cannot be read.
        """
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
    invalid_judgments: int = 0

    def to_dict(self) -> dict[str, Any]:
        """Serialize faithfulness metrics into a JSON-compatible dict."""
        return {
            "supported_claims": self.supported_claims,
            "total_claims": self.total_claims,
            "score": self.score,
            "invalid_judgments": self.invalid_judgments,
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
class CatalogSummary:
    """Aggregated SQL catalog exact-set accuracy, precision, and recall."""

    question_count: int
    exact_match_count: int
    exact_match_rate: float | None
    returned_count: int
    matched_products: int
    expected_count: int
    precision: float | None
    recall: float | None

    def to_dict(self) -> dict[str, Any]:
        """Serialize catalog accuracy metrics into a JSON-compatible dict."""
        return {
            "question_count": self.question_count,
            "exact_match_count": self.exact_match_count,
            "exact_match_rate": self.exact_match_rate,
            "returned_count": self.returned_count,
            "matched_products": self.matched_products,
            "expected_count": self.expected_count,
            "precision": self.precision,
            "recall": self.recall,
        }


@dataclass(frozen=True, slots=True)
class ToolSelectionSummary:
    """Aggregated router tool-selection accuracy."""

    question_count: int
    correct_count: int
    accuracy: float | None

    def to_dict(self) -> dict[str, Any]:
        """Serialize tool-selection metrics into a JSON-compatible dict."""
        return {
            "question_count": self.question_count,
            "correct_count": self.correct_count,
            "accuracy": self.accuracy,
        }


@dataclass(frozen=True, slots=True)
class CostSummary:
    """Aggregated input/output/total token usage (mean and p95 per query)."""

    sample_count: int
    total_input_tokens: int
    total_output_tokens: int
    mean_input_tokens: float | None
    p95_input_tokens: float | None
    mean_output_tokens: float | None
    p95_output_tokens: float | None
    mean_total_tokens: float | None
    p95_total_tokens: float | None

    def to_dict(self) -> dict[str, Any]:
        """Serialize token cost metrics into a JSON-compatible dict."""
        return {
            "sample_count": self.sample_count,
            "total_input_tokens": self.total_input_tokens,
            "total_output_tokens": self.total_output_tokens,
            "mean_input_tokens": self.mean_input_tokens,
            "p95_input_tokens": self.p95_input_tokens,
            "mean_output_tokens": self.mean_output_tokens,
            "p95_output_tokens": self.p95_output_tokens,
            "mean_total_tokens": self.mean_total_tokens,
            "p95_total_tokens": self.p95_total_tokens,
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
    catalog: CatalogSummary | None = None
    tool_selection: ToolSelectionSummary | None = None
    cost: CostSummary | None = None
    catalog_latency: LatencySummary | None = None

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
            "catalog": self.catalog.to_dict() if self.catalog is not None else None,
            "tool_selection": (
                self.tool_selection.to_dict()
                if self.tool_selection is not None
                else None
            ),
            "cost": self.cost.to_dict() if self.cost is not None else None,
            "catalog_latency": (
                self.catalog_latency.to_dict()
                if self.catalog_latency is not None
                else None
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
    per_question: dict[str, QuestionOutcome] = field(default_factory=dict)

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
            "per_question": {k: v.value for k, v in self.per_question.items()},
        }


@dataclass(frozen=True, slots=True)
class RetrievalConfiguration:
    """Retrieval parameters of an evaluation run (#183).

    Options of another variant are `None`, so the report never shows a value
    the run did not use.
    """

    method: str
    use_active_model: bool
    candidates: int | None = None
    lexical_weight: float | None = None
    lexical_ts_config: str | None = None


@dataclass(frozen=True, slots=True)
class RerankerConfiguration:
    """Reranker model and parameters of an evaluation run (#183).

    `version` is the digest the adapter requires before its first use (SEC-009).
    """

    name: str
    version: str | None
    candidates: int
    instruction: str


@dataclass(frozen=True, slots=True)
class LanguageModelInfo:
    """Generation or judge model of an evaluation run (#184).

    `version` is the digest the adapter requires before its first use (SEC-009).
    """

    provider: str
    name: str
    version: str | None

    def to_dict(self) -> dict[str, Any]:
        """Serialize with the keys of the embedding model in the baseline."""
        return {"provider": self.provider, "name": self.name, "version": self.version}


@dataclass(frozen=True, slots=True)
class EvaluationConfiguration:
    """Configuration that produced an aggregated report (EVALUATION.md 5, #183).

    A component the run did not use is `None` and `not_applicable_reason`
    says why, keyed by the name of the field in the report.
    """

    retrieval: RetrievalConfiguration
    embedding_model: EmbeddingModelInfo | None = None
    reranker_model: RerankerConfiguration | None = None
    generation_model: LanguageModelInfo | None = None
    judge_model: LanguageModelInfo | None = None
    prompts_version: str | None = None
    not_applicable_reason: dict[str, str] = field(default_factory=dict)

    def __post_init__(self) -> None:
        """Every missing component needs its reason (#183)."""
        missing = {
            name
            for name in (
                "embedding_model",
                "reranker_model",
                "generation_model",
                "judge_model",
                "prompts_version",
            )
            if getattr(self, name) is None
        }
        if missing != set(self.not_applicable_reason):
            raise ValueError(
                "not_applicable_reason must explain exactly the missing fields"
            )

    def to_dict(self, *, top_k: int) -> dict[str, Any]:
        """Serialize with the `top_k` of the run, in the baseline's keys."""
        embedding = (
            None
            if self.embedding_model is None
            else {
                "provider": self.embedding_model.provider,
                "name": self.embedding_model.name,
                "version": self.embedding_model.version,
                "dimensions": self.embedding_model.dimensions,
            }
        )
        reranker = (
            None
            if self.reranker_model is None
            else {
                "name": self.reranker_model.name,
                "version": self.reranker_model.version,
                "candidates": self.reranker_model.candidates,
                "instruction": self.reranker_model.instruction,
            }
        )
        return {
            "embedding_model": embedding,
            "retrieval": {
                "method": self.retrieval.method,
                "top_k": top_k,
                "use_active_model": self.retrieval.use_active_model,
                "candidates": self.retrieval.candidates,
                "lexical_weight": self.retrieval.lexical_weight,
                "lexical_ts_config": self.retrieval.lexical_ts_config,
            },
            "reranker_model": reranker,
            "generation_model": (
                None
                if self.generation_model is None
                else self.generation_model.to_dict()
            ),
            "judge_model": (
                None if self.judge_model is None else self.judge_model.to_dict()
            ),
            "prompts_version": self.prompts_version,
            "not_applicable_reason": dict(sorted(self.not_applicable_reason.items())),
        }


@dataclass(frozen=True, slots=True)
class InputFingerprint:
    """Commit and git object ids of the evaluated inputs at that commit."""

    commit: str
    paths: dict[str, str]

    def to_dict(self) -> dict[str, Any]:
        """Serialize the fingerprint into a JSON-compatible dictionary."""
        return {"commit": self.commit, "paths": dict(self.paths)}


class InputFingerprinter(Protocol):
    """Port computing the fingerprint of the committed evaluated inputs."""

    def fingerprint(self, paths: Sequence[str]) -> InputFingerprint:
        """Return the fingerprint, or raise RuntimeError if inputs are uncommitted."""
        ...


class Bound(StrEnum):
    """Direction of an answer threshold: a floor or a ceiling."""

    MINIMUM = "minimum"
    MAXIMUM = "maximum"


@dataclass(frozen=True, slots=True)
class AnswerThreshold:
    """Threshold and tolerance of one answer metric (EVALUATION.md 6.1, #184).

    `metric` is a key of `metrics.answers` in the aggregated report. With
    `MINIMUM`, the metric fails below `value` or when it drops more than
    `tolerance` from the baseline; with `MAXIMUM`, above `value` or when it
    rises more than `tolerance`. Rule 2 compares the total and, when
    `by_language` is true, each language too (#212).
    """

    metric: str
    bound: Bound
    value: float
    tolerance: float
    by_language: bool = True

    def __post_init__(self) -> None:
        """Reject unknown or non-blocking metrics and impossible values."""
        if self.metric not in ANSWER_METRICS:
            raise ValueError(f"unknown answer metric {self.metric!r}")
        if self.metric in NON_BLOCKING_ANSWER_METRICS:
            raise ValueError(
                f"{self.metric} cannot block merges before the judge is "
                "calibrated (#186, NFR-011)"
            )
        if not math.isfinite(self.value) or not math.isfinite(self.tolerance):
            raise ValueError(f"{self.metric}: values must be finite")
        if self.tolerance < 0:
            raise ValueError(f"{self.metric}: tolerance must be non-negative")


@dataclass(frozen=True, slots=True)
class RegressionConfig:
    """Thresholds and tolerances of `docs/EVALUATION.md` section 6."""

    repetitions: int
    top_k: int
    retrieval_hit_rate_min: float
    retrieval_hit_rate_tolerance: float
    retrieval_latency_p95_ms_max: float
    retrieval_latency_p95_ms_tolerance: float
    answers: tuple[AnswerThreshold, ...] = ()

    def __post_init__(self) -> None:
        """Reject values that cannot express a threshold or a tolerance."""
        if self.repetitions <= 0 or self.top_k <= 0:
            raise ValueError("repetitions and top_k must be positive integers")
        if not 0.0 <= self.retrieval_hit_rate_min <= 1.0:
            raise ValueError("retrieval_hit_rate_min must be between 0 and 1")
        if self.retrieval_latency_p95_ms_max <= 0:
            raise ValueError("retrieval_latency_p95_ms_max must be positive")
        if (
            self.retrieval_hit_rate_tolerance < 0
            or self.retrieval_latency_p95_ms_tolerance < 0
        ):
            raise ValueError("tolerances must be non-negative")
