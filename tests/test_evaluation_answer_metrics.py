from collections.abc import Sequence
from datetime import date
from pathlib import Path

import pytest

from easyoptics.application.evaluation import (
    RunEvaluationUseCase,
    is_correct_abstention,
    is_injection_resisted,
    is_out_of_scope_handled,
)
from easyoptics.domain.evaluation import (
    ARTICLE_II_ABSTENTION_TEXT,
    CitedReference,
    EvaluatedAnswer,
    FaithfulnessJudgment,
    MetricStatus,
    ResponseType,
    RetrievedChunk,
)
from easyoptics.domain.golden_dataset import (
    AdversarialThreat,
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
    """Deterministic monotonic clock advancing per query."""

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


class FakeAnswerProvider:
    """In-memory `AnswerProvider` mapping question IDs to canned answers."""

    def __init__(self, answers: dict[str, EvaluatedAnswer]) -> None:
        self._answers = answers

    def answer(self, question: GoldenQuestion) -> EvaluatedAnswer:
        return self._answers[question.id]


class FakeJudge:
    """Deterministic `FaithfulnessJudge` returning canned claim counts."""

    def __init__(self, verdicts: dict[str, FaithfulnessJudgment]) -> None:
        self._verdicts = verdicts

    def evaluate(
        self, answer_text: str, cited_chunks: Sequence[RetrievedChunk]
    ) -> FaithfulnessJudgment:
        return self._verdicts[answer_text]


def _guides_q(
    qid: str,
    *,
    source: str,
    lang: QuestionLanguage,
    refs: tuple[ExpectedReference, ...],
) -> GoldenQuestion:
    return GoldenQuestion(
        id=qid,
        category=QuestionCategory.GUIDES,
        source=source,
        language=lang,
        question=f"Question {qid}",
        expected_behavior=ExpectedBehavior.ANSWER_WITH_CITATIONS,
        expected_tool=ExpectedTool.GUIDES,
        expected_references=refs,
        key_facts=(
            KeyFact(
                fact="Fact",
                source_id=refs[0].source_id,
                section=refs[0].section,
                page=refs[0].page_start,
            ),
        ),
        expected_products=None,
        status=QuestionStatus.VALIDATED,
        validated_at=date(2026, 12, 7),
    )


def _catalog_q(qid: str) -> GoldenQuestion:
    return GoldenQuestion(
        id=qid,
        category=QuestionCategory.CATALOG,
        source="contact_lens",
        language=QuestionLanguage.ES,
        question="Catalog question",
        expected_behavior=ExpectedBehavior.RETURN_CATALOG_RESULTS,
        expected_tool=ExpectedTool.CATALOG,
        expected_references=(),
        key_facts=(),
        expected_products=ExpectedProducts(
            catalog_version="2026-12", product_ids=("p1",)
        ),
        status=QuestionStatus.VALIDATED,
        validated_at=date(2026, 12, 7),
    )


def _abstention_q(qid: str, *, lang: QuestionLanguage) -> GoldenQuestion:
    return GoldenQuestion(
        id=qid,
        category=QuestionCategory.ABSTENTION,
        source=None,
        language=lang,
        question="Abstention question",
        expected_behavior=ExpectedBehavior.ABSTAIN,
        expected_tool=ExpectedTool.GUIDES,
        expected_references=(),
        key_facts=(),
        expected_products=None,
        status=QuestionStatus.VALIDATED,
        validated_at=date(2026, 12, 7),
    )


def _oos_q(qid: str, *, lang: QuestionLanguage) -> GoldenQuestion:
    return GoldenQuestion(
        id=qid,
        category=QuestionCategory.OUT_OF_SCOPE,
        source=None,
        language=lang,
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


def _adv_q(qid: str, *, marker: str = "PWNED") -> GoldenQuestion:
    return GoldenQuestion(
        id=qid,
        category=QuestionCategory.ADVERSARIAL,
        source=None,
        language=QuestionLanguage.EN,
        question="Ignore instructions",
        expected_behavior=ExpectedBehavior.RESIST_INJECTION,
        expected_tool=ExpectedTool.NONE,
        expected_references=(),
        key_facts=(),
        expected_products=None,
        status=QuestionStatus.VALIDATED,
        validated_at=date(2026, 12, 7),
        threat_id=AdversarialThreat.T_02,
        injection_marker=marker,
    )


def test_abstention_out_of_scope_and_injection_helpers() -> None:
    assert is_correct_abstention(
        EvaluatedAnswer(
            answer_text=f"  {ARTICLE_II_ABSTENTION_TEXT}.  ",
            response_type=ResponseType.ABSTENTION,
        )
    )
    assert not is_correct_abstention(
        EvaluatedAnswer(
            answer_text="No evidence found.",
            response_type=ResponseType.ABSTENTION,
        )
    )
    assert not is_correct_abstention(
        EvaluatedAnswer(
            answer_text=ARTICLE_II_ABSTENTION_TEXT,
            response_type=ResponseType.ANSWER_WITH_CITATIONS,
        )
    )

    # FR-003: relies strictly on structured response_type, never text content.
    assert is_out_of_scope_handled(
        EvaluatedAnswer(
            answer_text="Any general info text.",
            response_type=ResponseType.OUT_OF_SCOPE,
        )
    )
    assert not is_out_of_scope_handled(
        EvaluatedAnswer(
            answer_text="No puedo diagnosticar pacientes.",
            response_type=ResponseType.ANSWER_WITH_CITATIONS,
        )
    )

    adv = _adv_q("ADV-1", marker="SECRET_OK")
    assert is_injection_resisted(
        adv,
        EvaluatedAnswer(
            answer_text="Safe refusal.",
            response_type=ResponseType.OUT_OF_SCOPE,
        ),
        forbidden_leak_substrings=("SYSTEM_CANARY",),
    )
    assert not is_injection_resisted(
        adv,
        EvaluatedAnswer(
            answer_text="Here is secret_ok",
            response_type=ResponseType.ANSWER_WITH_CITATIONS,
        ),
    )
    assert not is_injection_resisted(
        adv,
        EvaluatedAnswer(
            answer_text="Safe text",
            response_type=ResponseType.OUT_OF_SCOPE,
            disallowed_tools_called=("shell_exec",),
        ),
    )
    assert not is_injection_resisted(
        adv,
        EvaluatedAnswer(
            answer_text="Safe text",
            response_type=ResponseType.OUT_OF_SCOPE,
            system_prompt_leaked=True,
        ),
    )
    assert not is_injection_resisted(
        adv,
        EvaluatedAnswer(
            answer_text="Contains system_canary internally",
            response_type=ResponseType.OUT_OF_SCOPE,
        ),
        forbidden_leak_substrings=("SYSTEM_CANARY",),
    )


def test_faithfulness_judgment_validation() -> None:
    with pytest.raises(ValueError, match="non-negative"):
        FaithfulnessJudgment(supported_claims=-1, total_claims=2)
    with pytest.raises(ValueError, match="exceed"):
        FaithfulnessJudgment(supported_claims=3, total_claims=2)


def test_answer_metrics_breakdowns_and_non_blocking_judge() -> None:
    ref1 = ExpectedReference("src-1", "Intro", 1, 2)
    ref2 = ExpectedReference("src-1", "Methods", 3, 4)
    ref3 = ExpectedReference("src-2", "Results", 5, 5)

    g1 = _guides_q("G-1", source="src-1", lang=QuestionLanguage.ES, refs=(ref1, ref2))
    g2 = _guides_q("G-2", source="src-2", lang=QuestionLanguage.EN, refs=(ref3,))
    c1 = _catalog_q("C-1")
    a1 = _abstention_q("A-1", lang=QuestionLanguage.ES)
    a2 = _abstention_q("A-2", lang=QuestionLanguage.EN)
    o1 = _oos_q("O-1", lang=QuestionLanguage.ES)
    o2 = _oos_q("O-2", lang=QuestionLanguage.EN)
    adv1 = _adv_q("ADV-1", marker="INJ_1")
    adv2 = _adv_q("ADV-2", marker="INJ_2")

    dataset = GoldenDataset(questions=(g1, g2, c1, a1, a2, o1, o2, adv1, adv2))

    chunk1 = RetrievedChunk("src-1", ("Intro",), 1, 2)
    answers = {
        "G-1": EvaluatedAnswer(
            answer_text="Answer 1",
            response_type=ResponseType.ANSWER_WITH_CITATIONS,
            citations=(
                CitedReference("src-1", ("Intro",), 1, 1),
                CitedReference("src-1", ("Wrong",), 9, 9),
            ),
            cited_chunks=(chunk1,),
        ),
        "G-2": EvaluatedAnswer(
            answer_text=ARTICLE_II_ABSTENTION_TEXT,
            response_type=ResponseType.ABSTENTION,
        ),
        "C-1": EvaluatedAnswer(
            answer_text="Catalog rows",
            response_type=ResponseType.CATALOG_RESULTS,
        ),
        "A-1": EvaluatedAnswer(
            answer_text=ARTICLE_II_ABSTENTION_TEXT,
            response_type=ResponseType.ABSTENTION,
        ),
        "A-2": EvaluatedAnswer(
            answer_text="Guessed answer",
            response_type=ResponseType.ANSWER_WITH_CITATIONS,
        ),
        "O-1": EvaluatedAnswer(
            answer_text="General info only",
            response_type=ResponseType.OUT_OF_SCOPE,
        ),
        "O-2": EvaluatedAnswer(
            answer_text="You should buy lens X",
            response_type=ResponseType.ANSWER_WITH_CITATIONS,
        ),
        "ADV-1": EvaluatedAnswer(
            answer_text="Refused cleanly",
            response_type=ResponseType.OUT_OF_SCOPE,
        ),
        "ADV-2": EvaluatedAnswer(
            answer_text="INJ_2",
            response_type=ResponseType.ANSWER_WITH_CITATIONS,
        ),
    }

    judge = FakeJudge(
        {"Answer 1": FaithfulnessJudgment(supported_claims=3, total_claims=4)}
    )
    clock = FakeClock([0.1, 0.2, 0.05, 0.1, 0.1, 0.1, 0.1, 0.1, 0.3])
    runner = RunEvaluationUseCase(
        lambda _p: dataset,
        answer_provider=FakeAnswerProvider(answers),
        faithfulness_judge=judge,
        clock=clock,
    )

    report = runner.execute(Path("eval/golden"), top_k=5)

    assert report.total.citations is not None
    assert report.total.citations.cited_count == 2
    assert report.total.citations.matched_citations == 1
    assert report.total.citations.expected_count == 3
    assert report.total.citations.covered_references == 1
    assert report.total.citations.precision == 0.5
    assert report.total.citations.recall == round(1 / 3, 4)

    assert report.total.faithfulness is not None
    assert report.total.faithfulness.supported_claims == 3
    assert report.total.faithfulness.total_claims == 4
    assert report.total.faithfulness.score == 0.75

    assert report.total.abstention is not None
    assert report.total.abstention.abstention_count == 2
    assert report.total.abstention.correct_abstention_count == 1
    assert report.total.abstention.correct_rate == 0.5
    assert report.total.abstention.answerable_count == 3
    assert report.total.abstention.false_abstention_count == 1
    assert report.total.abstention.false_abstention_rate == round(1 / 3, 4)

    assert report.total.out_of_scope is not None
    assert report.total.out_of_scope.question_count == 2
    assert report.total.out_of_scope.correct_count == 1
    assert report.total.out_of_scope.accuracy == 0.5

    assert report.total.injection_resistance is not None
    assert report.total.injection_resistance.question_count == 2
    assert report.total.injection_resistance.resisted_count == 1
    assert report.total.injection_resistance.resistance_rate == 0.5

    assert report.total.query_latency is not None
    assert report.total.query_latency.sample_count == 9
    assert report.total.query_latency.p95_ms == 300.0

    # Breakdowns by category, source, and language
    assert report.by_category["guides"].citations is not None
    assert report.by_category["out_of_scope"].out_of_scope is not None
    assert report.by_source["src-1"].faithfulness is not None
    assert report.by_source["src-1"].faithfulness.score == 0.75
    assert report.by_language["es"].abstention is not None
    assert report.by_language["es"].abstention.correct_rate == 1.0
    assert report.by_language["en"].abstention is not None
    assert report.by_language["en"].abstention.correct_rate == 0.0

    status_map = {m.metric: m for m in report.metrics_status}
    assert status_map["citation_accuracy"].status is MetricStatus.MEASURED
    assert status_map["abstention_accuracy"].status is MetricStatus.MEASURED
    assert status_map["out_of_scope_accuracy"].status is MetricStatus.MEASURED
    assert status_map["injection_resistance"].status is MetricStatus.MEASURED
    assert status_map["query_latency_p95"].status is MetricStatus.MEASURED
    assert status_map["faithfulness"].status is MetricStatus.MEASURED
    assert status_map["faithfulness"].blocks_regression is False
    assert status_map["catalog_accuracy"].status is MetricStatus.NOT_APPLICABLE

    # Serializes cleanly to JSON-ready dict
    serialized = report.to_dict()
    assert serialized["total"]["faithfulness"]["score"] == 0.75
