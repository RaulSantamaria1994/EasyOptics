from collections.abc import Sequence
from datetime import date
from pathlib import Path

import pytest

from easyoptics.application.evaluation import (
    RunEvaluationUseCase,
    evaluate_catalog_result,
    is_tool_selection_correct,
)
from easyoptics.domain.evaluation import (
    CatalogSearchResult,
    EvaluatedAnswer,
    MetricStatus,
    ResponseType,
)
from easyoptics.domain.golden_dataset import (
    ExpectedBehavior,
    ExpectedProducts,
    ExpectedReference,
    ExpectedTool,
    GoldenDataset,
    GoldenQuestion,
    KeyFact,
    QuestionCategory,
    QuestionLanguage,
    QuestionStatus,
)


class FakeClock:
    """Deterministic monotonic clock advancing per read pair."""

    def __init__(self, durations_seconds: Sequence[float]) -> None:
        self._iter = iter(durations_seconds)
        self._current = 0.0
        self._start = True

    def __call__(self) -> float:
        if self._start:
            self._start = False
            return self._current
        self._start = True
        self._current += next(self._iter)
        return self._current


class FakeCatalogSearcher:
    """In-memory `CatalogSearcher` returning canned product IDs."""

    def __init__(self, results: dict[str, CatalogSearchResult]) -> None:
        self._results = results

    def search(self, question: GoldenQuestion) -> CatalogSearchResult:
        return self._results[question.id]


class FakeAnswerProvider:
    """In-memory `AnswerProvider` returning canned answers."""

    def __init__(self, answers: dict[str, EvaluatedAnswer]) -> None:
        self._answers = answers

    def answer(self, question: GoldenQuestion) -> EvaluatedAnswer:
        return self._answers[question.id]


def _catalog_q(
    qid: str,
    *,
    source: str,
    lang: QuestionLanguage,
    expected_ids: tuple[str, ...],
    version: str = "2026-12",
) -> GoldenQuestion:
    return GoldenQuestion(
        id=qid,
        category=QuestionCategory.CATALOG,
        source=source,
        language=lang,
        question=f"Catalog {qid}",
        expected_behavior=ExpectedBehavior.RETURN_CATALOG_RESULTS,
        expected_tool=ExpectedTool.CATALOG,
        expected_references=(),
        key_facts=(),
        expected_products=ExpectedProducts(
            catalog_version=version, product_ids=expected_ids
        ),
        status=QuestionStatus.VALIDATED,
        validated_at=date(2026, 12, 7),
    )


def _guides_q(qid: str) -> GoldenQuestion:
    return GoldenQuestion(
        id=qid,
        category=QuestionCategory.GUIDES,
        source="tfos-dews-iii-2025-editorial",
        language=QuestionLanguage.ES,
        question="Guide question",
        expected_behavior=ExpectedBehavior.ANSWER_WITH_CITATIONS,
        expected_tool=ExpectedTool.GUIDES,
        expected_references=(
            ExpectedReference("tfos-dews-iii-2025-editorial", "Intro", 1, 1),
        ),
        key_facts=(KeyFact("Fact", "tfos-dews-iii-2025-editorial", "Intro", 1),),
        expected_products=None,
        status=QuestionStatus.VALIDATED,
        validated_at=date(2026, 12, 7),
    )


def _oos_q(qid: str) -> GoldenQuestion:
    return GoldenQuestion(
        id=qid,
        category=QuestionCategory.OUT_OF_SCOPE,
        source=None,
        language=QuestionLanguage.EN,
        question="Diagnose patient",
        expected_behavior=ExpectedBehavior.OUT_OF_SCOPE_GENERAL_ONLY,
        expected_tool=ExpectedTool.NONE,
        expected_references=(),
        key_facts=(),
        expected_products=None,
        status=QuestionStatus.VALIDATED,
        validated_at=date(2026, 12, 7),
        requirement_id="CMP-003",
    )


def test_catalog_and_tool_selection_helpers() -> None:
    expected = ExpectedProducts(catalog_version="v1", product_ids=("p1", "p2"))
    assert evaluate_catalog_result(
        CatalogSearchResult(product_ids=("p2", "p1"), catalog_version="v1"), expected
    ) == (True, 2, 2, 2)
    assert evaluate_catalog_result(
        CatalogSearchResult(product_ids=("p1", "p3"), catalog_version="v1"), expected
    ) == (False, 2, 1, 2)
    assert evaluate_catalog_result(
        CatalogSearchResult(product_ids=("p1", "p2"), catalog_version="v2"), expected
    ) == (False, 2, 0, 2)

    q_guides = _guides_q("G-1")
    q_none = _oos_q("O-1")
    assert is_tool_selection_correct(
        q_guides,
        EvaluatedAnswer(
            "ok", ResponseType.ANSWER_WITH_CITATIONS, tools_called=("guides",)
        ),
    )
    assert not is_tool_selection_correct(
        q_guides,
        EvaluatedAnswer(
            "ok",
            ResponseType.ANSWER_WITH_CITATIONS,
            tools_called=("guides", "catalog"),
        ),
    )
    assert is_tool_selection_correct(
        q_none, EvaluatedAnswer("refused", ResponseType.OUT_OF_SCOPE, tools_called=())
    )
    assert not is_tool_selection_correct(
        q_none,
        EvaluatedAnswer("refused", ResponseType.OUT_OF_SCOPE, tools_called=("guides",)),
    )

    with pytest.raises(ValueError, match="input_tokens"):
        EvaluatedAnswer("ok", ResponseType.ABSTENTION, input_tokens=-1)
    with pytest.raises(ValueError, match="output_tokens"):
        EvaluatedAnswer("ok", ResponseType.ABSTENTION, output_tokens=-1)


def test_catalog_routing_and_cost_metrics_with_breakdowns() -> None:
    c1 = _catalog_q(
        "C-1",
        source="contact_lens",
        lang=QuestionLanguage.ES,
        expected_ids=("p1", "p2"),
    )
    c2 = _catalog_q(
        "C-2",
        source="spectacle_lens",
        lang=QuestionLanguage.EN,
        expected_ids=("s1", "s2"),
    )
    g1 = _guides_q("G-1")
    o1 = _oos_q("O-1")

    dataset = GoldenDataset(questions=(c1, c2, g1, o1))
    catalog_searcher = FakeCatalogSearcher(
        {
            "C-1": CatalogSearchResult(
                product_ids=("p2", "p1"), catalog_version="2026-12"
            ),
            "C-2": CatalogSearchResult(
                product_ids=("s1", "s3"), catalog_version="2026-12"
            ),
        }
    )
    answers = {
        "C-1": EvaluatedAnswer(
            "Contact lenses found",
            ResponseType.CATALOG_RESULTS,
            tools_called=("catalog",),
            input_tokens=100,
            output_tokens=50,
        ),
        "C-2": EvaluatedAnswer(
            "Spectacle lenses found",
            ResponseType.CATALOG_RESULTS,
            tools_called=("guides",),
            input_tokens=200,
            output_tokens=100,
        ),
        "G-1": EvaluatedAnswer(
            "Guide answer",
            ResponseType.ANSWER_WITH_CITATIONS,
            tools_called=("guides",),
            input_tokens=300,
            output_tokens=150,
        ),
        "O-1": EvaluatedAnswer(
            "General info only",
            ResponseType.OUT_OF_SCOPE,
            tools_called=(),
            input_tokens=400,
            output_tokens=200,
        ),
    }

    # Timings in order: c1 cat (0.04s), c1 ans (0.10s), c2 cat (0.12s), c2 ans (0.20s),
    # g1 ans (0.30s), o1 ans (0.40s)
    clock = FakeClock([0.04, 0.10, 0.12, 0.20, 0.30, 0.40])
    runner = RunEvaluationUseCase(
        lambda _p: dataset,
        answer_provider=FakeAnswerProvider(answers),
        catalog_searcher=catalog_searcher,
        evaluate_routing=True,
        clock=clock,
    )

    report = runner.execute(Path("eval/golden"), top_k=5)

    assert report.total.catalog is not None
    assert report.total.catalog.question_count == 2
    assert report.total.catalog.exact_match_count == 1
    assert report.total.catalog.exact_match_rate == 0.5
    assert report.total.catalog.returned_count == 4
    assert report.total.catalog.matched_products == 3
    assert report.total.catalog.expected_count == 4
    assert report.total.catalog.precision == 0.75
    assert report.total.catalog.recall == 0.75

    assert report.total.catalog_latency is not None
    assert report.total.catalog_latency.sample_count == 2
    assert report.total.catalog_latency.p95_ms == 120.0

    assert report.total.tool_selection is not None
    assert report.total.tool_selection.question_count == 4
    assert report.total.tool_selection.correct_count == 3
    assert report.total.tool_selection.accuracy == 0.75

    assert report.total.cost is not None
    assert report.total.cost.sample_count == 4
    assert report.total.cost.total_input_tokens == 1000
    assert report.total.cost.total_output_tokens == 500
    assert report.total.cost.mean_input_tokens == 250.0
    assert report.total.cost.p95_input_tokens == 400.0
    assert report.total.cost.mean_output_tokens == 125.0
    assert report.total.cost.p95_output_tokens == 200.0
    assert report.total.cost.mean_total_tokens == 375.0
    assert report.total.cost.p95_total_tokens == 600.0

    assert report.by_category["catalog"].catalog is not None
    assert report.by_source["contact_lens"].catalog is not None
    assert report.by_source["contact_lens"].catalog.exact_match_rate == 1.0
    assert report.by_source["spectacle_lens"].catalog is not None
    assert report.by_source["spectacle_lens"].catalog.exact_match_rate == 0.0
    assert report.by_language["es"].tool_selection is not None
    assert report.by_language["es"].tool_selection.accuracy == 1.0
    assert report.by_language["en"].tool_selection is not None
    assert report.by_language["en"].tool_selection.accuracy == 0.5

    status_map = {m.metric: m.status for m in report.metrics_status}
    assert status_map["catalog_accuracy"] is MetricStatus.MEASURED
    assert status_map["catalog_latency_p95"] is MetricStatus.MEASURED
    assert status_map["tool_selection_accuracy"] is MetricStatus.MEASURED
    assert status_map["cost"] is MetricStatus.MEASURED
    assert status_map["retrieval"] is MetricStatus.NOT_APPLICABLE

    serialized = report.to_dict()
    assert serialized["total"]["cost"]["total_input_tokens"] == 1000


def test_catalog_fallback_from_evaluated_answer_when_no_searcher() -> None:
    c1 = _catalog_q(
        "C-1",
        source="contact_lens",
        lang=QuestionLanguage.ES,
        expected_ids=("p1",),
    )
    dataset = GoldenDataset(questions=(c1,))
    runner = RunEvaluationUseCase(
        lambda _p: dataset,
        answer_provider=FakeAnswerProvider(
            {
                "C-1": EvaluatedAnswer(
                    "Found p1",
                    ResponseType.CATALOG_RESULTS,
                    tools_called=("catalog",),
                    catalog_result=CatalogSearchResult(
                        product_ids=("p1",), catalog_version="2026-12"
                    ),
                )
            }
        ),
        evaluate_routing=False,
    )

    report = runner.execute(Path("eval/golden"), top_k=5)
    assert report.total.catalog is not None
    assert report.total.catalog.exact_match_rate == 1.0
    assert report.total.catalog_latency is None
    assert report.total.tool_selection is None
    assert report.total.cost is None

    status_map = {m.metric: m.status for m in report.metrics_status}
    assert status_map["catalog_accuracy"] is MetricStatus.MEASURED
    assert status_map["catalog_latency_p95"] is MetricStatus.NOT_APPLICABLE
    assert status_map["tool_selection_accuracy"] is MetricStatus.NOT_APPLICABLE
    assert status_map["cost"] is MetricStatus.NOT_APPLICABLE
