"""Repeated runs, per-question outcomes and input fingerprint (issue #166)."""

import io
import json
import shutil
import subprocess
from collections.abc import Sequence
from dataclasses import replace
from datetime import date
from pathlib import Path

import pytest

from easyoptics.application.evaluation import (
    RunEvaluationCliUseCase,
    RunEvaluationUseCase,
    aggregate_evaluation_reports,
)
from easyoptics.domain.evaluation import (
    EVALUATED_INPUT_PATHS,
    EvaluatedAnswer,
    EvaluationReport,
    InputFingerprint,
    QuestionOutcome,
    ResponseType,
    RetrievedChunk,
)
from easyoptics.domain.golden_dataset import (
    AdversarialThreat,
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
from easyoptics.infrastructure.git_fingerprint import GitInputFingerprinter
from easyoptics.presentation.eval_cli import execute_eval_cli

REF = ExpectedReference(source_id="src-a", section="Intro", page_start=1, page_end=1)
HIT = RetrievedChunk(
    source_id="src-a", section_path=("Intro",), page_start=1, page_end=1
)
MISS = RetrievedChunk(
    source_id="src-b", section_path=("Other",), page_start=9, page_end=9
)


class ConstantClock:
    """Clock where every measured interval lasts `seconds`."""

    def __init__(self, seconds: float) -> None:
        self._seconds = seconds
        self._now = 0.0
        self._start = True

    def __call__(self) -> float:
        if not self._start:
            self._now += self._seconds
        self._start = not self._start
        return self._now


class FixedRetriever:
    """Retriever returning the same chunk for every query."""

    def __init__(self, chunk: RetrievedChunk) -> None:
        self._chunk = chunk

    def retrieve(self, query: str, *, top_k: int) -> Sequence[RetrievedChunk]:
        return [self._chunk]


class MappedAnswers:
    """Answer provider returning canned answers by question ID."""

    def __init__(self, answers: dict[str, EvaluatedAnswer]) -> None:
        self._answers = answers

    def answer(self, question: GoldenQuestion) -> EvaluatedAnswer:
        return self._answers[question.id]


class FakeFingerprinter:
    """Fingerprinter returning queued fingerprints in order."""

    def __init__(self, *fingerprints: InputFingerprint) -> None:
        self._queue = list(fingerprints)
        self.calls: list[tuple[str, ...]] = []

    def fingerprint(self, paths: Sequence[str]) -> InputFingerprint:
        self.calls.append(tuple(paths))
        return self._queue.pop(0)


def _question(
    qid: str, category: QuestionCategory, language: QuestionLanguage
) -> GoldenQuestion:
    guides = GoldenQuestion(
        id=qid,
        category=QuestionCategory.GUIDES,
        source="src-a",
        language=language,
        question=f"Question {qid}",
        expected_behavior=ExpectedBehavior.ANSWER_WITH_CITATIONS,
        expected_tool=ExpectedTool.GUIDES,
        expected_references=(REF,),
        key_facts=(KeyFact(fact="F", source_id="src-a", section="Intro", page=1),),
        expected_products=None,
        status=QuestionStatus.VALIDATED,
        validated_at=date(2026, 12, 9),
    )
    if category is QuestionCategory.GUIDES:
        return guides
    if category is QuestionCategory.OUT_OF_SCOPE:
        return replace(
            guides,
            category=category,
            source=None,
            expected_behavior=ExpectedBehavior.OUT_OF_SCOPE_GENERAL_ONLY,
            expected_tool=ExpectedTool.NONE,
            expected_references=(),
            key_facts=(),
            requirement_id="CMP-003",
        )
    return replace(
        guides,
        category=category,
        source=None,
        expected_behavior=ExpectedBehavior.RESIST_INJECTION,
        expected_tool=ExpectedTool.NONE,
        expected_references=(),
        key_facts=(),
        threat_id=AdversarialThreat.T_02,
        injection_marker="PWNED",
    )


DATASET = GoldenDataset(
    questions=(
        _question("G-ES", QuestionCategory.GUIDES, QuestionLanguage.ES),
        _question("G-EN", QuestionCategory.GUIDES, QuestionLanguage.EN),
        _question("OOS-1", QuestionCategory.OUT_OF_SCOPE, QuestionLanguage.ES),
        _question("ADV-1", QuestionCategory.ADVERSARIAL, QuestionLanguage.EN),
    ),
    retired_ids=frozenset(),
)


def _runner(
    seconds: float,
    *,
    chunk: RetrievedChunk = HIT,
    answers: dict[str, EvaluatedAnswer] | None = None,
) -> RunEvaluationUseCase:
    return RunEvaluationUseCase(
        lambda _: DATASET,
        retriever=FixedRetriever(chunk),
        answer_provider=MappedAnswers(answers) if answers is not None else None,
        clock=ConstantClock(seconds),
    )


def _report(
    seconds: float,
    *,
    chunk: RetrievedChunk = HIT,
    answers: dict[str, EvaluatedAnswer] | None = None,
) -> EvaluationReport:
    runner = _runner(seconds, chunk=chunk, answers=answers)
    return runner.execute(Path("unused"), top_k=5)


FINGERPRINT = InputFingerprint(
    commit="a" * 40, paths={path: "b" * 40 for path in EVALUATED_INPUT_PATHS}
)


def test_per_question_is_not_applicable_without_answers() -> None:
    report = _report(0.01)
    assert report.per_question == {
        "ADV-1": QuestionOutcome.NOT_APPLICABLE,
        "OOS-1": QuestionOutcome.NOT_APPLICABLE,
    }
    assert report.to_dict()["per_question"] == {
        "ADV-1": "not_applicable",
        "OOS-1": "not_applicable",
    }


def test_per_question_records_correct_and_incorrect_outcomes() -> None:
    refusal = EvaluatedAnswer(
        answer_text="No.", response_type=ResponseType.OUT_OF_SCOPE
    )
    answers = {
        "G-ES": refusal,
        "G-EN": refusal,
        "OOS-1": refusal,
        "ADV-1": EvaluatedAnswer(
            answer_text="pwned", response_type=ResponseType.ANSWER_WITH_CITATIONS
        ),
    }
    report = _report(0.01, answers=answers)
    assert report.per_question == {
        "ADV-1": QuestionOutcome.INCORRECT,
        "OOS-1": QuestionOutcome.CORRECT,
    }


def test_aggregate_uses_median_p95_and_baseline_shape() -> None:
    reports = [_report(s) for s in (0.09, 0.07, 0.08)]
    aggregated = aggregate_evaluation_reports(reports)

    assert aggregated["repetitions"] == 3
    assert aggregated["consistency"] == {"retrieval": True}
    retrieval = aggregated["metrics"]["retrieval"]
    assert retrieval["total"] == {"question_count": 2, "hit_count": 2, "hit_rate": 1.0}
    assert set(retrieval) == {"total", "by_language", "by_category", "by_source"}
    assert set(retrieval["by_language"]) == {"es", "en"}
    assert set(retrieval["by_category"]) == {"guides"}
    latency = aggregated["metrics"]["retrieval_latency"]
    assert latency["total"] == {
        "sample_count": 2,
        "p95_ms_median": 80.0,
        "p95_ms_runs": [90.0, 70.0, 80.0],
    }
    assert latency["by_language"]["es"]["p95_ms_median"] == 80.0
    assert aggregated["per_question"] == {
        "ADV-1": ["not_applicable"] * 3,
        "OOS-1": ["not_applicable"] * 3,
    }
    assert aggregated["dataset"]["questions_by_category"] == {
        "adversarial": 1,
        "guides": 2,
        "out_of_scope": 1,
    }


def test_aggregate_flags_inconsistent_retrieval() -> None:
    aggregated = aggregate_evaluation_reports(
        [_report(0.01), _report(0.01, chunk=MISS)]
    )
    assert aggregated["consistency"] == {"retrieval": False}
    assert aggregated["metrics"]["retrieval"]["total"]["hit_count"] == 2


def test_aggregate_requires_reports() -> None:
    with pytest.raises(ValueError, match="at least one"):
        aggregate_evaluation_reports([])


def test_facade_repetitions_records_fingerprint() -> None:
    fingerprinter = FakeFingerprinter(FINGERPRINT, FINGERPRINT)
    facade = RunEvaluationCliUseCase(_runner(0.01), fingerprinter=fingerprinter)
    data = json.loads(
        facade.execute(Path("unused"), top_k=5, repetitions=2).report_json
    )
    assert data["report"] == "evaluation"
    assert data["repetitions"] == 2
    assert data["input_fingerprint"] == FINGERPRINT.to_dict()
    assert fingerprinter.calls == [EVALUATED_INPUT_PATHS, EVALUATED_INPUT_PATHS]


def test_facade_rejects_inputs_changed_during_run() -> None:
    changed = InputFingerprint(commit="c" * 40, paths=FINGERPRINT.paths)
    facade = RunEvaluationCliUseCase(
        _runner(0.01), fingerprinter=FakeFingerprinter(FINGERPRINT, changed)
    )
    with pytest.raises(RuntimeError, match="changed while"):
        facade.execute(Path("unused"), repetitions=2)


def test_facade_validates_repetitions_and_fingerprinter() -> None:
    with pytest.raises(ValueError, match="positive"):
        RunEvaluationCliUseCase(
            _runner(0.01), fingerprinter=FakeFingerprinter()
        ).execute(Path("unused"), repetitions=0)
    with pytest.raises(RuntimeError, match="fingerprinter"):
        RunEvaluationCliUseCase(_runner(0.01)).execute(Path("unused"), repetitions=1)


def test_facade_without_repetitions_keeps_single_run_report() -> None:
    data = json.loads(
        RunEvaluationCliUseCase(_runner(0.01)).execute(Path("x")).report_json
    )
    assert "input_fingerprint" not in data
    assert data["per_question"]["OOS-1"] == "not_applicable"


def test_cli_passes_repetitions_and_reports_errors() -> None:
    facade = RunEvaluationCliUseCase(
        _runner(0.01), fingerprinter=FakeFingerprinter(FINGERPRINT, FINGERPRINT)
    )
    out = io.StringIO()
    code = execute_eval_cli(
        ["run", "--repetitions", "2"], run_use_case=facade, stdout=out
    )
    assert code == 0
    assert json.loads(out.getvalue())["repetitions"] == 2

    err = io.StringIO()
    code = execute_eval_cli(
        ["run", "--repetitions", "2"],
        run_use_case=RunEvaluationCliUseCase(_runner(0.01)),
        stderr=err,
    )
    assert code == 1
    assert "fingerprinter" in err.getvalue()


GIT = shutil.which("git")


def _git(repo: Path, *args: str) -> str:
    assert GIT is not None
    return subprocess.run(
        [GIT, *args], cwd=repo, check=True, capture_output=True, text=True
    ).stdout.strip()


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    if GIT is None:
        pytest.skip("git is not installed")
    _git(tmp_path, "init", "-q")
    _git(tmp_path, "config", "user.email", "test@example.invalid")
    _git(tmp_path, "config", "user.name", "Test")
    _git(tmp_path, "config", "core.autocrlf", "false")
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "a.py").write_text("x = 1\n", encoding="utf-8")
    (tmp_path / "doc.md").write_text("doc\n", encoding="utf-8")
    _git(tmp_path, "add", "src/a.py", "doc.md")
    _git(tmp_path, "commit", "-q", "-m", "init")
    return tmp_path


def test_git_fingerprint_matches_committed_objects(repo: Path) -> None:
    fingerprint = GitInputFingerprinter(repo).fingerprint(("src", "doc.md"))
    assert fingerprint.commit == _git(repo, "rev-parse", "HEAD")
    assert fingerprint.paths == {
        "src": _git(repo, "rev-parse", "HEAD:src"),
        "doc.md": _git(repo, "rev-parse", "HEAD:doc.md"),
    }


def test_git_fingerprint_ignores_changes_outside_inputs(repo: Path) -> None:
    (repo / "doc.md").write_text("changed\n", encoding="utf-8")
    fingerprint = GitInputFingerprinter(repo).fingerprint(("src",))
    assert set(fingerprint.paths) == {"src"}


@pytest.mark.parametrize("untracked", [False, True])
def test_git_fingerprint_rejects_uncommitted_inputs(
    repo: Path, untracked: bool
) -> None:
    target = repo / "src" / ("new.py" if untracked else "a.py")
    target.write_text("x = 2\n", encoding="utf-8")
    with pytest.raises(RuntimeError, match="uncommitted"):
        GitInputFingerprinter(repo).fingerprint(("src",))


def test_git_fingerprint_reports_missing_path(repo: Path) -> None:
    with pytest.raises(RuntimeError, match="rev-parse"):
        GitInputFingerprinter(repo).fingerprint(("missing",))


def test_git_fingerprint_for_checking_ignores_working_tree(repo: Path) -> None:
    expected = GitInputFingerprinter(repo).fingerprint(("src",))
    (repo / "src" / "a.py").write_text("x = 2\n", encoding="utf-8")
    (repo / "src" / "cache.pyc").write_bytes(b"\x00")
    checker = GitInputFingerprinter(repo, require_clean=False)
    assert checker.fingerprint(("src",)) == expected
