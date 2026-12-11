import io
import json
from collections.abc import Sequence
from datetime import date
from pathlib import Path

import pytest

from easyoptics.application.evaluation import (
    RunEvaluationCliUseCase,
    RunEvaluationUseCase,
    ValidateGoldenDatasetUseCase,
    chunk_matches_reference,
    nearest_rank_p95,
    retrieval_is_hit,
)
from easyoptics.bootstrap import (
    build_run_evaluation_cli_use_case,
    build_validate_dataset_use_case,
)
from easyoptics.domain.evaluation import (
    MetricStatus,
    RetrievedChunk,
)
from easyoptics.domain.golden_dataset import (
    ExpectedBehavior,
    ExpectedReference,
    ExpectedTool,
    GoldenDataset,
    GoldenQuestion,
    KeyFact,
    QuestionCategory,
    QuestionLanguage,
    QuestionStatus,
)
from easyoptics.presentation.eval_cli import execute_eval_cli

REPO_ROOT = Path(__file__).resolve().parents[1]


class FakeClock:
    """Deterministic monotonic clock advancing by fixed step per read."""

    def __init__(self, durations_seconds: Sequence[float]) -> None:
        self._iter = iter(durations_seconds)
        self._current = 0.0
        self._expect_start = True

    def __call__(self) -> float:
        if self._expect_start:
            self._expect_start = False
            return self._current
        self._expect_start = True
        self._current += next(self._iter)
        return self._current


class FakeRetriever:
    """In-memory `ChunkRetriever` returning canned chunks per query substring."""

    def __init__(self, responses: dict[str, tuple[RetrievedChunk, ...]]) -> None:
        self._responses = responses
        self.calls: list[tuple[str, int]] = []

    def retrieve(self, query: str, *, top_k: int) -> tuple[RetrievedChunk, ...]:
        self.calls.append((query, top_k))
        return self._responses.get(query, ())[:top_k]


def _make_guides_question(
    *,
    qid: str,
    source: str,
    language: QuestionLanguage,
    question_text: str,
    section: str = "Diagnosis",
    page_start: int = 3,
    page_end: int = 4,
    status: QuestionStatus = QuestionStatus.VALIDATED,
) -> GoldenQuestion:
    return GoldenQuestion(
        id=qid,
        category=QuestionCategory.GUIDES,
        source=source,
        language=language,
        question=question_text,
        expected_behavior=ExpectedBehavior.ANSWER_WITH_CITATIONS,
        expected_tool=ExpectedTool.GUIDES,
        expected_references=(
            ExpectedReference(
                source_id=source,
                section=section,
                page_start=page_start,
                page_end=page_end,
            ),
        ),
        key_facts=(
            KeyFact(
                fact="Paraphrased fact.",
                source_id=source,
                section=section,
                page=page_start,
            ),
        ),
        expected_products=None,
        status=status,
        validated_at=date(2026, 12, 7) if status is QuestionStatus.VALIDATED else None,
    )


def _make_abstention_question(qid: str) -> GoldenQuestion:
    return GoldenQuestion(
        id=qid,
        category=QuestionCategory.ABSTENTION,
        source=None,
        language=QuestionLanguage.ES,
        question="Unanswered question?",
        expected_behavior=ExpectedBehavior.ABSTAIN,
        expected_tool=ExpectedTool.GUIDES,
        expected_references=(),
        key_facts=(),
        expected_products=None,
        status=QuestionStatus.VALIDATED,
        validated_at=date(2026, 12, 7),
    )


def test_chunk_matching_and_top_k_cutoff() -> None:
    ref = ExpectedReference(
        source_id="src-a",
        section="Diagnosis",
        page_start=5,
        page_end=6,
    )
    exact_part = RetrievedChunk(
        source_id="src-a",
        section_path=("3. Methods", "  diagnosis  "),
        page_start=4,
        page_end=5,
    )
    full_path_ref = ExpectedReference(
        source_id="src-a",
        section="3. Methods > Diagnosis",
        page_start=5,
        page_end=5,
    )
    wrong_source = RetrievedChunk(
        source_id="src-b",
        section_path=("Diagnosis",),
        page_start=5,
        page_end=5,
    )
    wrong_pages = RetrievedChunk(
        source_id="src-a",
        section_path=("Diagnosis",),
        page_start=7,
        page_end=8,
    )

    assert chunk_matches_reference(exact_part, ref)
    assert chunk_matches_reference(exact_part, full_path_ref)
    assert not chunk_matches_reference(wrong_source, ref)
    assert not chunk_matches_reference(wrong_pages, ref)

    assert not retrieval_is_hit([wrong_source, exact_part], [ref], top_k=1)
    assert retrieval_is_hit([wrong_source, exact_part], [ref], top_k=2)


def test_nearest_rank_p95() -> None:
    assert nearest_rank_p95([]) is None
    values = [float(i * 10) for i in range(1, 21)]
    assert nearest_rank_p95(values) == 190.0


def test_runner_computes_breakdowns_ignores_drafts_and_marks_unbuilt_metrics() -> None:
    q1 = _make_guides_question(
        qid="G-1",
        source="tfos-a",
        language=QuestionLanguage.ES,
        question_text="Pregunta 1",
    )
    q2 = _make_guides_question(
        qid="G-2",
        source="tfos-a",
        language=QuestionLanguage.EN,
        question_text="Question 2",
    )
    q3 = _make_guides_question(
        qid="G-3",
        source="imi-b",
        language=QuestionLanguage.ES,
        question_text="Pregunta 3",
    )
    q_draft = _make_guides_question(
        qid="G-DRAFT",
        source="imi-b",
        language=QuestionLanguage.ES,
        question_text="Draft ignored",
        status=QuestionStatus.DRAFT,
    )
    q_abs = _make_abstention_question("A-1")

    dataset = GoldenDataset(questions=(q1, q2, q3, q_draft, q_abs))
    retriever = FakeRetriever(
        {
            "Pregunta 1": (
                RetrievedChunk(
                    source_id="tfos-a",
                    section_path=("Diagnosis",),
                    page_start=3,
                    page_end=3,
                ),
            ),
            "Question 2": (
                RetrievedChunk(
                    source_id="tfos-a",
                    section_path=("Other",),
                    page_start=3,
                    page_end=3,
                ),
            ),
            "Pregunta 3": (
                RetrievedChunk(
                    source_id="imi-b",
                    section_path=("1. Overview", "Diagnosis"),
                    page_start=4,
                    page_end=6,
                ),
            ),
        }
    )
    clock = FakeClock([0.050, 0.200, 0.100])
    runner = RunEvaluationUseCase(
        lambda _path: dataset,
        retriever=retriever,
        clock=clock,
    )

    report = runner.execute(Path("eval/golden"), top_k=3)

    assert report.total_questions == 5
    assert report.validated_questions == 4
    assert report.ignored_drafts == 1
    assert len(retriever.calls) == 3

    assert report.total.question_count == 4
    assert report.total.retrieval is not None
    assert report.total.retrieval.question_count == 3
    assert report.total.retrieval.hit_count == 2
    assert report.total.retrieval.hit_rate == round(2 / 3, 4)
    assert report.total.latency is not None
    assert report.total.latency.sample_count == 3
    assert report.total.latency.p95_ms == 200.0

    assert report.by_category["guides"].retrieval is not None
    assert report.by_category["guides"].retrieval.hit_count == 2
    assert report.by_category["abstention"].question_count == 1
    assert report.by_category["abstention"].retrieval is None

    assert report.by_source["tfos-a"].retrieval is not None
    assert report.by_source["tfos-a"].retrieval.hit_rate == 0.5
    assert report.by_source["imi-b"].retrieval is not None
    assert report.by_source["imi-b"].retrieval.hit_rate == 1.0

    assert report.by_language["es"].retrieval is not None
    assert report.by_language["es"].retrieval.hit_rate == 1.0
    assert report.by_language["en"].retrieval is not None
    assert report.by_language["en"].retrieval.hit_rate == 0.0

    status_map = {item.metric: item.status for item in report.metrics_status}
    assert status_map["retrieval"] is MetricStatus.MEASURED
    assert status_map["retrieval_latency_p95"] is MetricStatus.MEASURED
    assert status_map["citation_accuracy"] is MetricStatus.NOT_APPLICABLE
    assert status_map["faithfulness"] is MetricStatus.NOT_APPLICABLE
    assert status_map["catalog_accuracy"] is MetricStatus.NOT_APPLICABLE
    assert status_map["tool_selection_accuracy"] is MetricStatus.NOT_APPLICABLE


def test_runner_without_retriever_marks_retrieval_not_applicable() -> None:
    dataset = GoldenDataset(questions=(_make_abstention_question("A-1"),))
    runner = RunEvaluationUseCase(lambda _path: dataset, retriever=None)

    report = runner.execute(Path("eval/golden"), top_k=5)
    assert report.total.retrieval is None
    assert report.total.latency is None
    status_map = {item.metric: item.status for item in report.metrics_status}
    assert status_map["retrieval"] is MetricStatus.NOT_APPLICABLE
    assert status_map["retrieval_latency_p95"] is MetricStatus.NOT_APPLICABLE

    with pytest.raises(ValueError, match="top_k"):
        runner.execute(Path("eval/golden"), top_k=0)


def test_eval_cli_validate_and_run_with_repo_and_output(tmp_path: Path) -> None:
    stdout = io.StringIO()
    stderr = io.StringIO()
    manifest_path = REPO_ROOT / "data" / "sources.manifest.yaml"

    code = execute_eval_cli(
        [
            "validate-dataset",
            "--golden-dir",
            str(REPO_ROOT / "eval" / "golden"),
            "--manifest",
            str(manifest_path),
        ],
        validate_use_case=build_validate_dataset_use_case,
        stdout=stdout,
        stderr=stderr,
    )
    assert code == 0
    assert "VALIDATED_DATASET total=" in stdout.getvalue()
    assert "drafts=0" in stdout.getvalue()

    missing_dir = tmp_path / "missing"
    err_out = io.StringIO()
    fail_code = execute_eval_cli(
        [
            "validate-dataset",
            "--golden-dir",
            str(missing_dir),
            "--manifest",
            str(manifest_path),
        ],
        validate_use_case=ValidateGoldenDatasetUseCase(
            build_validate_dataset_use_case(manifest_path)._dataset_loader
        ),
        stdout=io.StringIO(),
        stderr=err_out,
    )
    assert fail_code == 1
    assert "ERROR:" in err_out.getvalue()

    report_path = tmp_path / "out" / "report.json"
    run_stdout = io.StringIO()
    run_code = execute_eval_cli(
        [
            "run",
            "--golden-dir",
            str(REPO_ROOT / "eval" / "golden"),
            "--manifest",
            str(manifest_path),
            "--top-k",
            "5",
            "--output",
            str(report_path),
        ],
        run_use_case=build_run_evaluation_cli_use_case,
        stdout=run_stdout,
        stderr=io.StringIO(),
    )
    assert run_code == 0
    assert "REPORT_WRITTEN" in run_stdout.getvalue()
    parsed = json.loads(report_path.read_text(encoding="utf-8"))
    assert parsed["top_k"] == 5
    assert parsed["validated_questions"] >= 10
    assert parsed["ignored_drafts"] == 0
    assert len(parsed["metrics_status"]) == 12
    assert isinstance(
        RunEvaluationCliUseCase(RunEvaluationUseCase(lambda _p: GoldenDataset(()))),
        RunEvaluationCliUseCase,
    )
