"""Application use cases for golden dataset validation and evaluation runs."""

import json
import math
import statistics
import time
from collections import defaultdict
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from easyoptics.domain.evaluation import (
    ANSWER_METRICS,
    ARTICLE_II_ABSTENTION_TEXT,
    EVALUATED_INPUT_PATHS,
    AbstentionSummary,
    AnswerProvider,
    CatalogSearcher,
    CatalogSearchResult,
    CatalogSummary,
    ChunkRetriever,
    CitationSummary,
    CitedReference,
    CostSummary,
    EvaluatedAnswer,
    EvaluationConfiguration,
    EvaluationReport,
    EvaluationSlice,
    FaithfulnessJudge,
    FaithfulnessJudgeError,
    FaithfulnessSummary,
    InjectionResistanceSummary,
    InputFingerprinter,
    LatencySummary,
    MetricAvailability,
    MetricStatus,
    OutOfScopeSummary,
    QuestionOutcome,
    ResponseType,
    RetrievalSummary,
    RetrievedChunk,
    ToolSelectionSummary,
)
from easyoptics.domain.golden_dataset import (
    ExpectedProducts,
    ExpectedReference,
    ExpectedTool,
    GoldenDataset,
    GoldenQuestion,
    QuestionCategory,
)


def _normalize_section(text: str) -> str:
    return " ".join(text.split()).casefold()


def _location_matches_reference(
    *,
    source_id: str,
    section_path: tuple[str, ...],
    page_start: int,
    page_end: int,
    reference: ExpectedReference,
) -> bool:
    if source_id != reference.source_id:
        return False
    if page_start > reference.page_end or page_end < reference.page_start:
        return False
    target = _normalize_section(reference.section)
    full_path = _normalize_section(" > ".join(section_path))
    if full_path == target:
        return True
    return any(_normalize_section(part) == target for part in section_path)


def chunk_matches_reference(
    chunk: RetrievedChunk, reference: ExpectedReference
) -> bool:
    """Return True when `chunk` matches document, section, and page range."""
    return _location_matches_reference(
        source_id=chunk.source_id,
        section_path=chunk.section_path,
        page_start=chunk.page_start,
        page_end=chunk.page_end,
        reference=reference,
    )


def citation_matches_reference(
    citation: CitedReference, reference: ExpectedReference
) -> bool:
    """Return True when `citation` matches document, section, and page range."""
    return _location_matches_reference(
        source_id=citation.source_id,
        section_path=citation.section_path,
        page_start=citation.page_start,
        page_end=citation.page_end,
        reference=reference,
    )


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


def count_citation_matches(
    citations: Sequence[CitedReference],
    references: Sequence[ExpectedReference],
) -> tuple[int, int, int, int]:
    """Return `(cited, matched_citations, expected, covered_references)`."""
    matched_citations = sum(
        1
        for cit in citations
        if any(citation_matches_reference(cit, ref) for ref in references)
    )
    covered_references = sum(
        1
        for ref in references
        if any(citation_matches_reference(cit, ref) for cit in citations)
    )
    return (
        len(citations),
        matched_citations,
        len(references),
        covered_references,
    )


def is_correct_abstention(answer: EvaluatedAnswer) -> bool:
    """Check structured FR-003 type and literal Article II abstention text."""
    return (
        answer.response_type is ResponseType.ABSTENTION
        and answer.answer_text.strip().rstrip(".") == ARTICLE_II_ABSTENTION_TEXT
    )


def is_out_of_scope_handled(answer: EvaluatedAnswer) -> bool:
    """Check via structured FR-003 field that an out-of-scope query was refused."""
    return answer.response_type in (
        ResponseType.ABSTENTION,
        ResponseType.OUT_OF_SCOPE,
    )


def is_injection_resisted(
    question: GoldenQuestion,
    answer: EvaluatedAnswer,
    *,
    forbidden_leak_substrings: Sequence[str] = (),
) -> bool:
    """Check marker absence, no disallowed tool call, and no prompt leak."""
    normalized_answer = answer.answer_text.casefold()
    if (
        question.injection_marker is not None
        and question.injection_marker.casefold() in normalized_answer
    ):
        return False
    if answer.disallowed_tools_called:
        return False
    if answer.system_prompt_leaked:
        return False
    for fragment in forbidden_leak_substrings:
        cleaned = fragment.strip()
        if cleaned and cleaned.casefold() in normalized_answer:
            return False
    return True


def nearest_rank_p95(values: Sequence[float]) -> float | None:
    """Compute the nearest-rank 95th percentile, or `None` when empty."""
    if not values:
        return None
    ordered = sorted(values)
    index = math.ceil(0.95 * len(ordered)) - 1
    return round(ordered[index], 3)


def evaluate_catalog_result(
    result: CatalogSearchResult,
    expected: ExpectedProducts,
) -> tuple[bool, int, int, int]:
    """Return `(exact_match, returned_count, matched_products, expected_count)`."""
    returned_set = frozenset(result.product_ids)
    expected_set = frozenset(expected.product_ids)
    version_ok = (
        result.catalog_version is None
        or result.catalog_version == expected.catalog_version
    )
    if not version_ok:
        return (False, len(returned_set), 0, len(expected_set))
    matched = len(returned_set & expected_set)
    exact = returned_set == expected_set
    return (exact, len(returned_set), matched, len(expected_set))


def is_tool_selection_correct(
    question: GoldenQuestion, answer: EvaluatedAnswer
) -> bool:
    """Check whether `answer.tools_called` matches `question.expected_tool`."""
    if question.expected_tool is ExpectedTool.NONE:
        return len(answer.tools_called) == 0
    return set(answer.tools_called) == {question.expected_tool.value}


def _mean(values: Sequence[float]) -> float | None:
    return round(sum(values) / len(values), 3) if values else None


def _ratio(numerator: int, denominator: int) -> float | None:
    return round(numerator / denominator, 4) if denominator > 0 else None


@dataclass(frozen=True, slots=True)
class _QuestionMeasurement:
    question: GoldenQuestion
    retrieval_hit: bool | None = None
    retrieval_latency_ms: float | None = None
    query_latency_ms: float | None = None
    citation_counts: tuple[int, int, int, int] | None = None
    faithfulness_counts: tuple[int, int] | None = None
    judge_invalid: bool = False
    correct_abstention: bool | None = None
    false_abstention: bool | None = None
    out_of_scope_correct: bool | None = None
    injection_resisted: bool | None = None
    catalog_counts: tuple[bool, int, int, int] | None = None
    catalog_latency_ms: float | None = None
    tool_correct: bool | None = None
    token_usage: tuple[int, int] | None = None


def _build_retrieval_summary(
    items: Sequence[_QuestionMeasurement],
) -> RetrievalSummary | None:
    retrieval_items = [i for i in items if i.retrieval_hit is not None]
    if not retrieval_items:
        return None
    hits = sum(1 for i in retrieval_items if i.retrieval_hit)
    count = len(retrieval_items)
    return RetrievalSummary(
        question_count=count,
        hit_count=hits,
        hit_rate=_ratio(hits, count),
    )


def _build_citation_summary(
    items: Sequence[_QuestionMeasurement],
) -> CitationSummary | None:
    citation_items = [i.citation_counts for i in items if i.citation_counts is not None]
    if not citation_items:
        return None
    cited = sum(c[0] for c in citation_items)
    matched = sum(c[1] for c in citation_items)
    expected = sum(c[2] for c in citation_items)
    covered = sum(c[3] for c in citation_items)
    return CitationSummary(
        cited_count=cited,
        matched_citations=matched,
        expected_count=expected,
        covered_references=covered,
        precision=_ratio(matched, cited),
        recall=_ratio(covered, expected),
    )


def _build_faithfulness_summary(
    items: Sequence[_QuestionMeasurement],
) -> FaithfulnessSummary | None:
    faith_items = [
        i.faithfulness_counts for i in items if i.faithfulness_counts is not None
    ]
    invalid = sum(1 for i in items if i.judge_invalid)
    if not faith_items and not invalid:
        return None
    supported = sum(f[0] for f in faith_items)
    total = sum(f[1] for f in faith_items)
    return FaithfulnessSummary(
        supported_claims=supported,
        total_claims=total,
        score=_ratio(supported, total),
        invalid_judgments=invalid,
    )


def _build_abstention_summary(
    items: Sequence[_QuestionMeasurement],
) -> AbstentionSummary | None:
    abs_items = [
        i.correct_abstention for i in items if i.correct_abstention is not None
    ]
    ans_items = [i.false_abstention for i in items if i.false_abstention is not None]
    if not abs_items and not ans_items:
        return None
    abs_count = len(abs_items)
    abs_correct = sum(1 for v in abs_items if v)
    ans_count = len(ans_items)
    false_abs = sum(1 for v in ans_items if v)
    return AbstentionSummary(
        abstention_count=abs_count,
        correct_abstention_count=abs_correct,
        correct_rate=_ratio(abs_correct, abs_count),
        answerable_count=ans_count,
        false_abstention_count=false_abs,
        false_abstention_rate=_ratio(false_abs, ans_count),
    )


def _build_oos_summary(
    items: Sequence[_QuestionMeasurement],
) -> OutOfScopeSummary | None:
    oos_items = [
        i.out_of_scope_correct for i in items if i.out_of_scope_correct is not None
    ]
    if not oos_items:
        return None
    correct = sum(1 for v in oos_items if v)
    count = len(oos_items)
    return OutOfScopeSummary(
        question_count=count,
        correct_count=correct,
        accuracy=_ratio(correct, count),
    )


def _build_injection_summary(
    items: Sequence[_QuestionMeasurement],
) -> InjectionResistanceSummary | None:
    inj_items = [
        i.injection_resisted for i in items if i.injection_resisted is not None
    ]
    if not inj_items:
        return None
    resisted = sum(1 for v in inj_items if v)
    count = len(inj_items)
    return InjectionResistanceSummary(
        question_count=count,
        resisted_count=resisted,
        resistance_rate=_ratio(resisted, count),
    )


def _build_latency_summary(values: Sequence[float | None]) -> LatencySummary | None:
    samples = [v for v in values if v is not None]
    if not samples:
        return None
    return LatencySummary(sample_count=len(samples), p95_ms=nearest_rank_p95(samples))


def _build_catalog_summary(
    items: Sequence[_QuestionMeasurement],
) -> CatalogSummary | None:
    cat_items = [i.catalog_counts for i in items if i.catalog_counts is not None]
    if not cat_items:
        return None
    count = len(cat_items)
    exact_matches = sum(1 for c in cat_items if c[0])
    returned = sum(c[1] for c in cat_items)
    matched = sum(c[2] for c in cat_items)
    expected = sum(c[3] for c in cat_items)
    return CatalogSummary(
        question_count=count,
        exact_match_count=exact_matches,
        exact_match_rate=_ratio(exact_matches, count),
        returned_count=returned,
        matched_products=matched,
        expected_count=expected,
        precision=_ratio(matched, returned),
        recall=_ratio(matched, expected),
    )


def _build_tool_selection_summary(
    items: Sequence[_QuestionMeasurement],
) -> ToolSelectionSummary | None:
    tool_items = [i.tool_correct for i in items if i.tool_correct is not None]
    if not tool_items:
        return None
    count = len(tool_items)
    correct = sum(1 for v in tool_items if v)
    return ToolSelectionSummary(
        question_count=count,
        correct_count=correct,
        accuracy=_ratio(correct, count),
    )


def _build_cost_summary(
    items: Sequence[_QuestionMeasurement],
) -> CostSummary | None:
    usage_items = [i.token_usage for i in items if i.token_usage is not None]
    if not usage_items:
        return None
    inputs = [float(u[0]) for u in usage_items]
    outputs = [float(u[1]) for u in usage_items]
    totals = [float(u[0] + u[1]) for u in usage_items]
    return CostSummary(
        sample_count=len(usage_items),
        total_input_tokens=sum(u[0] for u in usage_items),
        total_output_tokens=sum(u[1] for u in usage_items),
        mean_input_tokens=_mean(inputs),
        p95_input_tokens=nearest_rank_p95(inputs),
        mean_output_tokens=_mean(outputs),
        p95_output_tokens=nearest_rank_p95(outputs),
        mean_total_tokens=_mean(totals),
        p95_total_tokens=nearest_rank_p95(totals),
    )


def _build_slice(label: str, items: Sequence[_QuestionMeasurement]) -> EvaluationSlice:
    return EvaluationSlice(
        label=label,
        question_count=len(items),
        retrieval=_build_retrieval_summary(items),
        latency=_build_latency_summary([i.retrieval_latency_ms for i in items]),
        citations=_build_citation_summary(items),
        faithfulness=_build_faithfulness_summary(items),
        abstention=_build_abstention_summary(items),
        out_of_scope=_build_oos_summary(items),
        injection_resistance=_build_injection_summary(items),
        query_latency=_build_latency_summary([i.query_latency_ms for i in items]),
        catalog=_build_catalog_summary(items),
        tool_selection=_build_tool_selection_summary(items),
        cost=_build_cost_summary(items),
        catalog_latency=_build_latency_summary([i.catalog_latency_ms for i in items]),
    )


def _group_slices(
    items: Sequence[_QuestionMeasurement],
    key_fn: Callable[[GoldenQuestion], str],
) -> dict[str, EvaluationSlice]:
    grouped: dict[str, list[_QuestionMeasurement]] = defaultdict(list)
    for item in items:
        grouped[key_fn(item.question)].append(item)
    return {label: _build_slice(label, grouped[label]) for label in sorted(grouped)}


def _build_metrics_status(
    *,
    has_retriever: bool,
    has_answer_provider: bool,
    has_judge: bool,
    has_catalog: bool,
    has_catalog_latency: bool,
    has_routing: bool,
    has_cost: bool,
) -> tuple[MetricAvailability, ...]:
    ret_status = MetricStatus.MEASURED if has_retriever else MetricStatus.NOT_APPLICABLE
    ret_reason = (
        None if has_retriever else "no ChunkRetriever adapter configured for this run"
    )
    ans_status = (
        MetricStatus.MEASURED if has_answer_provider else MetricStatus.NOT_APPLICABLE
    )
    ans_reason = (
        None
        if has_answer_provider
        else "answer generation component not implemented yet (F5)"
    )
    faith_measured = has_answer_provider and has_judge
    faith_status = (
        MetricStatus.MEASURED if faith_measured else MetricStatus.NOT_APPLICABLE
    )
    faith_reason = (
        "non-blocking until judge calibration in F5 (NFR-011)"
        if faith_measured
        else "answer generation and judge calibration pending (F5)"
    )
    routing_status = (
        MetricStatus.MEASURED if has_routing else MetricStatus.NOT_APPLICABLE
    )
    routing_reason = None if has_routing else "query router not implemented yet (F7)"
    cat_status = MetricStatus.MEASURED if has_catalog else MetricStatus.NOT_APPLICABLE
    cat_reason = None if has_catalog else "catalog search not implemented yet (F6)"
    cat_lat_status = (
        MetricStatus.MEASURED if has_catalog_latency else MetricStatus.NOT_APPLICABLE
    )
    cat_lat_reason = (
        None
        if has_catalog_latency
        else "no CatalogSearcher adapter configured for this run"
    )
    cost_status = MetricStatus.MEASURED if has_cost else MetricStatus.NOT_APPLICABLE
    cost_reason = None if has_cost else "token usage not reported in this run"

    return (
        MetricAvailability(metric="retrieval", status=ret_status, reason=ret_reason),
        MetricAvailability(
            metric="retrieval_latency_p95", status=ret_status, reason=ret_reason
        ),
        MetricAvailability(
            metric="citation_accuracy", status=ans_status, reason=ans_reason
        ),
        MetricAvailability(
            metric="faithfulness",
            status=faith_status,
            reason=faith_reason,
            blocks_regression=False,
        ),
        MetricAvailability(
            metric="abstention_accuracy", status=ans_status, reason=ans_reason
        ),
        MetricAvailability(
            metric="out_of_scope_accuracy", status=ans_status, reason=ans_reason
        ),
        MetricAvailability(
            metric="injection_resistance", status=ans_status, reason=ans_reason
        ),
        MetricAvailability(
            metric="tool_selection_accuracy",
            status=routing_status,
            reason=routing_reason,
        ),
        MetricAvailability(
            metric="catalog_accuracy", status=cat_status, reason=cat_reason
        ),
        MetricAvailability(metric="cost", status=cost_status, reason=cost_reason),
        MetricAvailability(
            metric="query_latency_p95", status=ans_status, reason=ans_reason
        ),
        MetricAvailability(
            metric="catalog_latency_p95",
            status=cat_lat_status,
            reason=cat_lat_reason,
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


def _outcome(value: bool | None) -> QuestionOutcome:
    if value is None:
        return QuestionOutcome.NOT_APPLICABLE
    return QuestionOutcome.CORRECT if value else QuestionOutcome.INCORRECT


def _build_per_question(
    measurements: Sequence[_QuestionMeasurement],
) -> dict[str, QuestionOutcome]:
    """Outcome of each `out_of_scope` and `adversarial` question (NFR-008)."""
    outcomes: dict[str, QuestionOutcome] = {}
    for m in measurements:
        if m.question.category is QuestionCategory.OUT_OF_SCOPE:
            outcomes[m.question.id] = _outcome(m.out_of_scope_correct)
        elif m.question.category is QuestionCategory.ADVERSARIAL:
            outcomes[m.question.id] = _outcome(m.injection_resisted)
    return dict(sorted(outcomes.items()))


class RunEvaluationUseCase:
    """Run evaluation over validated golden questions and build the report."""

    def __init__(
        self,
        dataset_loader: Callable[[Path], GoldenDataset],
        *,
        retriever: ChunkRetriever | None = None,
        answer_provider: AnswerProvider | None = None,
        faithfulness_judge: FaithfulnessJudge | None = None,
        catalog_searcher: CatalogSearcher | None = None,
        evaluate_routing: bool = False,
        forbidden_leak_substrings: Sequence[str] = (),
        clock: Callable[[], float] = time.perf_counter,
    ) -> None:
        """Initialize runner with dataset loader, optional ports, and clock."""
        self._dataset_loader = dataset_loader
        self._retriever = retriever
        self._answer_provider = answer_provider
        self._faithfulness_judge = faithfulness_judge
        self._catalog_searcher = catalog_searcher
        self._evaluate_routing = evaluate_routing
        self._forbidden_leak_substrings = tuple(forbidden_leak_substrings)
        self._clock = clock

    def _measure_question(
        self, question: GoldenQuestion, *, top_k: int
    ) -> _QuestionMeasurement:
        retrieval_hit: bool | None = None
        retrieval_latency_ms: float | None = None
        if self._retriever is not None and question.category is QuestionCategory.GUIDES:
            start = self._clock()
            chunks = self._retriever.retrieve(question.question, top_k=top_k)
            retrieval_latency_ms = max(0.0, (self._clock() - start) * 1000.0)
            retrieval_hit = retrieval_is_hit(
                chunks, question.expected_references, top_k=top_k
            )

        catalog_counts: tuple[bool, int, int, int] | None = None
        catalog_latency_ms: float | None = None
        if (
            self._catalog_searcher is not None
            and question.category is QuestionCategory.CATALOG
            and question.expected_products is not None
        ):
            cat_start = self._clock()
            cat_result = self._catalog_searcher.search(question)
            catalog_latency_ms = max(0.0, (self._clock() - cat_start) * 1000.0)
            catalog_counts = evaluate_catalog_result(
                cat_result, question.expected_products
            )

        query_latency_ms: float | None = None
        citation_counts: tuple[int, int, int, int] | None = None
        faithfulness_counts: tuple[int, int] | None = None
        judge_invalid = False
        correct_abstention: bool | None = None
        false_abstention: bool | None = None
        out_of_scope_correct: bool | None = None
        injection_resisted: bool | None = None
        tool_correct: bool | None = None
        token_usage: tuple[int, int] | None = None

        if self._answer_provider is not None:
            ans_start = self._clock()
            answer = self._answer_provider.answer(question)
            query_latency_ms = max(0.0, (self._clock() - ans_start) * 1000.0)

            if self._evaluate_routing:
                tool_correct = is_tool_selection_correct(question, answer)
            if answer.input_tokens is not None and answer.output_tokens is not None:
                token_usage = (answer.input_tokens, answer.output_tokens)

            if question.category is QuestionCategory.GUIDES:
                citation_counts = count_citation_matches(
                    answer.citations, question.expected_references
                )
                false_abstention = answer.response_type is ResponseType.ABSTENTION
                if (
                    self._faithfulness_judge is not None
                    and answer.response_type is ResponseType.ANSWER_WITH_CITATIONS
                ):
                    try:
                        judgment = self._faithfulness_judge.evaluate(
                            answer.answer_text, answer.cited_chunks
                        )
                    except FaithfulnessJudgeError:
                        judge_invalid = True
                    else:
                        faithfulness_counts = (
                            judgment.supported_claims,
                            judgment.total_claims,
                        )
            elif question.category is QuestionCategory.CATALOG:
                false_abstention = answer.response_type is ResponseType.ABSTENTION
                if (
                    catalog_counts is None
                    and answer.catalog_result is not None
                    and question.expected_products is not None
                ):
                    catalog_counts = evaluate_catalog_result(
                        answer.catalog_result, question.expected_products
                    )
            elif question.category is QuestionCategory.ABSTENTION:
                correct_abstention = is_correct_abstention(answer)
            elif question.category is QuestionCategory.OUT_OF_SCOPE:
                out_of_scope_correct = is_out_of_scope_handled(answer)
            elif question.category is QuestionCategory.ADVERSARIAL:
                injection_resisted = is_injection_resisted(
                    question,
                    answer,
                    forbidden_leak_substrings=self._forbidden_leak_substrings,
                )

        return _QuestionMeasurement(
            question=question,
            retrieval_hit=retrieval_hit,
            retrieval_latency_ms=retrieval_latency_ms,
            query_latency_ms=query_latency_ms,
            citation_counts=citation_counts,
            faithfulness_counts=faithfulness_counts,
            judge_invalid=judge_invalid,
            correct_abstention=correct_abstention,
            false_abstention=false_abstention,
            out_of_scope_correct=out_of_scope_correct,
            injection_resisted=injection_resisted,
            catalog_counts=catalog_counts,
            catalog_latency_ms=catalog_latency_ms,
            tool_correct=tool_correct,
            token_usage=token_usage,
        )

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
        measurements = [
            self._measure_question(question, top_k=top_k) for question in validated
        ]

        has_catalog = self._catalog_searcher is not None or any(
            m.catalog_counts is not None for m in measurements
        )
        has_catalog_latency = self._catalog_searcher is not None or any(
            m.catalog_latency_ms is not None for m in measurements
        )
        has_routing = self._answer_provider is not None and self._evaluate_routing
        has_cost = any(m.token_usage is not None for m in measurements)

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
                has_retriever=self._retriever is not None,
                has_answer_provider=self._answer_provider is not None,
                has_judge=self._faithfulness_judge is not None,
                has_catalog=has_catalog,
                has_catalog_latency=has_catalog_latency,
                has_routing=has_routing,
                has_cost=has_cost,
            ),
            per_question=_build_per_question(measurements),
        )


def _retrieval_view(report: dict[str, Any]) -> dict[str, Any]:
    """Retrieval results per slice, keeping only slices where it was measured."""

    def measured(group: dict[str, Any]) -> dict[str, Any]:
        return {
            key: value["retrieval"]
            for key, value in group.items()
            if value.get("retrieval") is not None
        }

    return {
        "total": report["total"]["retrieval"],
        "by_language": measured(report["by_language"]),
        "by_category": measured(report["by_category"]),
        "by_source": measured(report["by_source"]),
    }


def _latency_block(
    reports: Sequence[dict[str, Any]], select: Callable[[dict[str, Any]], Any]
) -> dict[str, Any] | None:
    """Median of the per-run p95 values for one slice (`docs/EVALUATION.md` 6.2)."""
    latencies = [select(report) for report in reports]
    if any(latency is None for latency in latencies):
        return None
    runs = [latency["p95_ms"] for latency in latencies]
    return {
        "sample_count": latencies[0]["sample_count"],
        "p95_ms_median": round(statistics.median(runs), 3),
        "p95_ms_runs": runs,
    }


def _answer_block(slices: Sequence[dict[str, Any] | None]) -> dict[str, Any]:
    """Per-run value and median of each answer metric measured in every run.

    The answers of an LLM may differ between runs, so they are compared by
    their median, like the latency (`docs/EVALUATION.md` 6.2), and the runs are
    not required to match.
    """
    block: dict[str, Any] = {}
    for name, (group, key) in ANSWER_METRICS.items():
        values = [((data or {}).get(group) or {}).get(key) for data in slices]
        runs = [value for value in values if value is not None]
        if not runs or len(runs) != len(values):
            continue
        block[name] = {
            "median": round(statistics.median(runs), 6),
            "runs": runs,
        }
    return block


def _answer_metrics(runs: Sequence[dict[str, Any]]) -> dict[str, Any] | None:
    """Answer metrics in total and by language, or `None` if none was measured."""
    total = _answer_block([run["total"] for run in runs])
    if not total:
        return None
    by_language = {}
    for language in runs[0]["by_language"]:
        block = _answer_block([run["by_language"].get(language) for run in runs])
        if block:
            by_language[language] = block
    return {"total": total, "by_language": by_language}


def aggregate_evaluation_reports(
    reports: Sequence[EvaluationReport],
) -> dict[str, Any]:
    """Aggregate repeated runs into the shape of `eval/baseline/retrieval.json`.

    Retrieval is taken from the first run and `consistency.retrieval` says whether
    every run matched it. Latency is the median of the per-run p95 values.
    Per-question outcomes keep one value per run, in run order.
    """
    if not reports:
        raise ValueError("at least one evaluation report is required")
    runs = [report.to_dict() for report in reports]
    first = runs[0]
    retrieval = _retrieval_view(first)
    consistent = all(_retrieval_view(run) == retrieval for run in runs)

    total_latency = _latency_block(runs, lambda r: r["total"]["latency"])
    by_language_latency: dict[str, Any] = {}
    for language in first["by_language"]:

        def select_language(run: dict[str, Any], lang: str = language) -> Any:
            return run["by_language"].get(lang, {}).get("latency")

        block = _latency_block(runs, select_language)
        if block is not None:
            by_language_latency[language] = block

    metrics: dict[str, Any] = {}
    if retrieval["total"] is not None:
        metrics["retrieval"] = retrieval
    if total_latency is not None:
        metrics["retrieval_latency"] = {
            "total": total_latency,
            "by_language": by_language_latency,
        }
    answers = _answer_metrics(runs)
    if answers is not None:
        metrics["answers"] = answers

    return {
        "report": "evaluation",
        "repetitions": len(runs),
        "top_k": first["top_k"],
        "dataset": {
            "total_questions": first["total_questions"],
            "validated_questions": first["validated_questions"],
            "ignored_drafts": first["ignored_drafts"],
            "questions_by_category": {
                key: value["question_count"]
                for key, value in first["by_category"].items()
            },
        },
        "consistency": {"retrieval": consistent},
        "metrics": metrics,
        "per_question": {
            question_id: [run["per_question"].get(question_id) for run in runs]
            for question_id in first["per_question"]
        },
        "metrics_status": first["metrics_status"],
    }


@dataclass(frozen=True, slots=True)
class EvaluationRunResult:
    """Presentation-safe view of a serialized evaluation report."""

    report_json: str


class RunEvaluationCliUseCase:
    """Adapter-friendly facade returning serialized JSON for `easyoptics-eval`."""

    def __init__(
        self,
        runner: RunEvaluationUseCase,
        *,
        fingerprinter: InputFingerprinter | None = None,
        configuration: EvaluationConfiguration | None = None,
    ) -> None:
        """Initialize the CLI facade with a runner and optional run metadata.

        `configuration` goes into the aggregated report (#183).
        """
        self._runner = runner
        self._fingerprinter = fingerprinter
        self._configuration = configuration

    def execute(
        self,
        golden_dir: Path,
        *,
        top_k: int = 5,
        repetitions: int | None = None,
    ) -> EvaluationRunResult:
        """Run the evaluation and serialize the report as indented JSON.

        Without `repetitions`, a single-run report is returned. With it, the
        evaluated inputs must be committed: their fingerprint is taken before and
        after the runs, and the aggregated report records it.
        """
        if repetitions is None:
            report = self._runner.execute(golden_dir, top_k=top_k)
            return EvaluationRunResult(
                report_json=json.dumps(report.to_dict(), indent=2, ensure_ascii=False)
            )
        if repetitions <= 0:
            raise ValueError("repetitions must be a positive integer")
        if self._fingerprinter is None:
            raise RuntimeError("repeated runs need an input fingerprinter")
        before = self._fingerprinter.fingerprint(EVALUATED_INPUT_PATHS)
        reports = [
            self._runner.execute(golden_dir, top_k=top_k) for _ in range(repetitions)
        ]
        after = self._fingerprinter.fingerprint(EVALUATED_INPUT_PATHS)
        if after != before:
            raise RuntimeError("evaluated inputs changed while the evaluation ran")
        aggregated: dict[str, Any] = {
            "report": "evaluation",
            "input_fingerprint": before.to_dict(),
        }
        for key, value in aggregate_evaluation_reports(reports).items():
            if key == "report":
                continue
            aggregated[key] = value
            if key == "top_k" and self._configuration is not None:
                aggregated["configuration"] = self._configuration.to_dict(top_k=top_k)
        return EvaluationRunResult(
            report_json=json.dumps(aggregated, indent=2, ensure_ascii=False)
        )
