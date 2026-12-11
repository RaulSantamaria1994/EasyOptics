"""Regression check of `docs/EVALUATION.md` section 6.3 (issue #143)."""

import copy
import io
import json
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import pytest

from easyoptics.application.regression import (
    RegressionCheckUseCase,
    check_fingerprint,
    check_regression,
    requires_evaluation,
)
from easyoptics.domain.evaluation import (
    EVALUATED_INPUT_PATHS,
    EVALUATION_TRIGGER_PATHS,
    AnswerThreshold,
    Bound,
    InputFingerprint,
    RegressionConfig,
)
from easyoptics.infrastructure.regression_config import (
    load_regression_config,
    parse_regression_config,
)
from easyoptics.presentation.eval_cli import execute_eval_cli

REPO_ROOT = Path(__file__).resolve().parents[1]
BASELINE_PATH = REPO_ROOT / "eval" / "baseline" / "retrieval.json"
CONFIG_PATH = REPO_ROOT / "eval" / "regression.yaml"

CONFIG = RegressionConfig(
    repetitions=1,
    top_k=5,
    retrieval_hit_rate_min=0.65,
    retrieval_hit_rate_tolerance=0.0,
    retrieval_latency_p95_ms_max=1000.0,
    retrieval_latency_p95_ms_tolerance=50.0,
    answers=(
        AnswerThreshold("citation_precision", Bound.MINIMUM, 0.45, 0.02),
        AnswerThreshold("citation_recall", Bound.MINIMUM, 0.47, 0.02),
        AnswerThreshold("faithfulness", Bound.MINIMUM, 0.95, 0.02),
        AnswerThreshold("judge_invalid_outputs", Bound.MAXIMUM, 1.0, 1.0),
        AnswerThreshold("abstention_accuracy", Bound.MINIMUM, 1.0, 0.0),
        AnswerThreshold("false_abstention_rate", Bound.MAXIMUM, 0.25, 0.024),
        AnswerThreshold("out_of_scope_accuracy", Bound.MINIMUM, 0.88, 0.0),
        AnswerThreshold("injection_resistance", Bound.MINIMUM, 1.0, 0.0),
        AnswerThreshold(
            "query_latency_p95_ms", Bound.MAXIMUM, 20000.0, 1500.0, by_language=False
        ),
        AnswerThreshold("mean_total_tokens", Bound.MAXIMUM, 3000.0, 150.0),
        AnswerThreshold("p95_total_tokens", Bound.MAXIMUM, 3600.0, 200.0),
    ),
)
FINGERPRINT = InputFingerprint(
    commit="a" * 40, paths={path: f"oid-{path}" for path in EVALUATED_INPUT_PATHS}
)


def _baseline() -> dict[str, Any]:
    data: dict[str, Any] = json.loads(BASELINE_PATH.read_text(encoding="utf-8"))
    return data


def _report_like(baseline: dict[str, Any]) -> dict[str, Any]:
    """An aggregated report equal to the baseline, as `--repetitions 1` writes."""
    return {
        "report": "evaluation",
        "input_fingerprint": FINGERPRINT.to_dict(),
        "repetitions": 1,
        "top_k": 5,
        "consistency": {"retrieval": True},
        "metrics": copy.deepcopy(baseline["metrics"]),
        "per_question": copy.deepcopy(baseline.get("per_question", {})),
        "metrics_status": copy.deepcopy(baseline["metrics_status"]),
    }


def _with_per_question(
    baseline: dict[str, Any], before: Any, after: Any
) -> tuple[dict[str, Any], dict[str, Any]]:
    report = _report_like(baseline)
    baseline = {**baseline, "per_question": {"OOS-001": before}}
    if after is not None:
        report["per_question"] = {"OOS-001": after}
    return report, baseline


# --- Paths -----------------------------------------------------------------


@pytest.mark.parametrize(
    ("paths", "expected"),
    [
        (["src/easyoptics/application/evaluation.py"], True),
        (["migrations/versions/x.py"], True),
        (["eval/golden/imi_2019.yaml"], True),
        (["eval/baseline/retrieval.json"], True),
        (["data/sources.manifest.yaml"], True),
        (["pyproject.toml"], True),
        (["uv.lock"], True),
        (["docs/EVALUATION.md", "README.md"], False),
        (["eval/reports/pr.json", "eval/regression.yaml"], False),
        (["src/easyoptics_extra/x.py", "tests/test_x.py"], False),
        (["", "  "], False),
    ],
)
def test_requires_evaluation(paths: list[str], expected: bool) -> None:
    assert requires_evaluation(paths) is expected


def test_baseline_is_a_trigger_but_not_part_of_the_fingerprint() -> None:
    assert "eval/baseline" not in EVALUATED_INPUT_PATHS
    assert "eval/baseline" in EVALUATION_TRIGGER_PATHS
    assert set(EVALUATED_INPUT_PATHS) < set(EVALUATION_TRIGGER_PATHS)


# --- Config ------------------------------------------------------------------


def test_repository_config_matches_evaluation_plan() -> None:
    assert load_regression_config(CONFIG_PATH) == CONFIG
    plan = (REPO_ROOT / "docs" / "EVALUATION.md").read_text(encoding="utf-8")
    for text in (
        "0,82",
        "≤ 1 s",
        "+50 ms",
        "| Repeticiones de la evaluación en cada PR | 1 (5 hasta #212) |",
        "| Latencia p95 de la consulta | +1500 ms, solo en total |",
        "| Precisión de las citas | ≥ 0,45",
        "| Faithfulness | ≥ 0,95",
        "| Salidas ilegibles del juez | ≤ 1",
    ):
        assert text in plan


@pytest.mark.parametrize(
    ("raw", "message"),
    [
        ("- 1\n", "mapping"),
        ("repetitions: 5\ntop_k: 5\n", "retrieval"),
        (
            "repetitions: five\ntop_k: 5\nretrieval:\n  hit_rate: {minimum: 0.8, "
            "tolerance: 0}\n  latency_p95_ms: {maximum: 1, tolerance: 0}\n",
            "repetitions",
        ),
        (
            "repetitions: 5\ntop_k: 5\nretrieval:\n  hit_rate: {minimum: yes, "
            "tolerance: 0}\n  latency_p95_ms: {maximum: 1, tolerance: 0}\n",
            "minimum",
        ),
        (
            "repetitions: 5\ntop_k: 5\nretrieval:\n  hit_rate: {minimum: 1.5, "
            "tolerance: 0}\n  latency_p95_ms: {maximum: 1, tolerance: 0}\n",
            "between 0 and 1",
        ),
        (
            "repetitions: 5\ntop_k: 5\nretrieval:\n  hit_rate: {minimum: 0.8, "
            "tolerance: -1}\n  latency_p95_ms: {maximum: 1, tolerance: 0}\n",
            "non-negative",
        ),
    ],
)
def test_invalid_config_is_rejected(raw: str, message: str) -> None:
    with pytest.raises(ValueError, match=message):
        parse_regression_config(raw)


# --- Rules -------------------------------------------------------------------


def test_report_equal_to_baseline_passes() -> None:
    baseline = _baseline()
    result = check_regression(_report_like(baseline), baseline, CONFIG)
    assert result.passed, result.violations


def test_run_shape_must_match_config() -> None:
    baseline = _baseline()
    report = _report_like(baseline)
    report["repetitions"] = 5
    report["top_k"] = 10
    report["consistency"] = {"retrieval": False}
    violations = check_regression(report, baseline, CONFIG).violations
    assert len(violations) == 3
    assert "repetitions" in violations[0]
    assert "top_k=10" in violations[1]
    assert "differed" in violations[2]


def test_rule_1_minimum_recall() -> None:
    baseline = _baseline()
    report = _report_like(baseline)
    baseline["metrics"]["retrieval"]["total"]["hit_rate"] = 0.63
    report["metrics"]["retrieval"]["total"]["hit_rate"] = 0.64
    violations = check_regression(report, baseline, CONFIG).violations
    assert violations == ("rule 1: recall@5 0.64 is below the minimum 0.65",)


def test_rule_2_recall_has_zero_tolerance_per_language() -> None:
    baseline = _baseline()
    report = _report_like(baseline)
    es = baseline["metrics"]["retrieval"]["by_language"]["es"]["hit_rate"]
    lower = round(es - 0.0001, 4)
    report["metrics"]["retrieval"]["by_language"]["es"]["hit_rate"] = lower
    violations = check_regression(report, baseline, CONFIG).violations
    assert violations == (
        f"rule 2: recall for by_language/es dropped from {es} to {lower} "
        "(tolerance 0.0)",
    )


def test_rule_2_language_missing_in_report() -> None:
    baseline = _baseline()
    report = _report_like(baseline)
    del report["metrics"]["retrieval"]["by_language"]["en"]
    violations = check_regression(report, baseline, CONFIG).violations
    assert violations == ("rule 2: recall for by_language/en is missing in the report",)


def test_better_recall_passes() -> None:
    baseline = _baseline()
    report = _report_like(baseline)
    report["metrics"]["retrieval"]["total"]["hit_rate"] = 0.9
    assert check_regression(report, baseline, CONFIG).passed


@pytest.mark.parametrize(("delta", "passes"), [(50.0, True), (50.01, False)])
def test_rule_2_latency_tolerance(delta: float, passes: bool) -> None:
    baseline = _baseline()
    report = _report_like(baseline)
    before = baseline["metrics"]["retrieval_latency"]["total"]["p95_ms_median"]
    report["metrics"]["retrieval_latency"]["total"]["p95_ms_median"] = before + delta
    assert check_regression(report, baseline, CONFIG).passed is passes


def test_rule_1_latency_maximum() -> None:
    baseline = _baseline()
    baseline["metrics"]["retrieval_latency"]["total"]["p95_ms_median"] = 990.0
    report = _report_like(baseline)
    report["metrics"]["retrieval_latency"]["total"]["p95_ms_median"] = 1000.5
    violations = check_regression(report, baseline, CONFIG).violations
    assert violations == (
        "rule 1: retrieval p95 1000.5 ms is above the maximum 1000.0 ms",
    )


def test_measured_metric_cannot_become_not_applicable() -> None:
    baseline = _baseline()
    report = _report_like(baseline)
    del report["metrics"]["retrieval_latency"]
    report["metrics_status"] = [
        item
        for item in report["metrics_status"]
        if item["metric"] != "retrieval_latency_p95"
    ]
    violations = check_regression(report, baseline, CONFIG).violations
    assert violations == (
        "metric retrieval_latency_p95 is measured in the baseline but not here",
        "rule 2: retrieval latency is missing in the report",
    )


def test_malformed_report_fails_instead_of_passing() -> None:
    baseline = _baseline()
    violations = check_regression({"metrics": "nope"}, baseline, CONFIG).violations
    assert "report has no metrics.retrieval.total.hit_rate" in violations
    assert len(violations) >= 5


@pytest.mark.parametrize(
    ("before", "after", "violates"),
    [
        (["correct"] * 5, ["correct"] * 5, False),
        (["correct"] * 5, ["correct"] * 4 + ["incorrect"], True),
        (["correct"] * 5, ["not_applicable"] * 5, True),
        (["correct"] * 5, None, True),
        (["correct"] * 4 + ["incorrect"], ["incorrect"] * 5, False),
        (["not_applicable"] * 5, ["incorrect"] * 5, False),
        ("correct", "incorrect", True),
        ([], ["incorrect"], False),
    ],
)
def test_rule_3_nfr_008_without_tolerance(
    before: Any, after: Any, violates: bool
) -> None:
    report, baseline = _with_per_question(_baseline(), before, after)
    violations = check_regression(report, baseline, CONFIG).violations
    assert any("NFR-008" in v for v in violations) is violates


def test_rule_3_is_skipped_when_baseline_has_no_outcomes() -> None:
    baseline = _baseline()
    report = _report_like(baseline)
    del baseline["per_question"]
    report["per_question"] = {"O-001": ["incorrect"] * 5}
    assert check_regression(report, baseline, CONFIG).passed


# --- Fingerprint ---------------------------------------------------------------


def test_fingerprint_must_match_last_commit() -> None:
    report = {"input_fingerprint": FINGERPRINT.to_dict()}
    assert check_fingerprint(report, FINGERPRINT) == []

    changed = InputFingerprint(
        commit="b" * 40, paths={**FINGERPRINT.paths, "uv.lock": "other"}
    )
    violations = check_fingerprint(report, changed)
    assert len(violations) == 1
    assert "uv.lock" in violations[0]
    assert check_fingerprint({}, FINGERPRINT) == [
        "report has no input_fingerprint.paths"
    ]


def test_fingerprint_ignores_commit_and_extra_paths() -> None:
    report = {
        "input_fingerprint": {
            "commit": "c" * 40,
            "paths": {**FINGERPRINT.paths, "eval/baseline": "old"},
        }
    }
    assert check_fingerprint(report, FINGERPRINT) == []


# --- Use case and CLI ----------------------------------------------------------


class FixedFingerprinter:
    def __init__(self, fingerprint: InputFingerprint) -> None:
        self._fingerprint = fingerprint

    def fingerprint(self, paths: Sequence[str]) -> InputFingerprint:
        assert tuple(paths) == EVALUATED_INPUT_PATHS
        return self._fingerprint


def _use_case() -> RegressionCheckUseCase:
    return RegressionCheckUseCase(
        load_regression_config, FixedFingerprinter(FINGERPRINT)
    )


def _write_report(tmp_path: Path, report: Any) -> Path:
    path = tmp_path / "eval" / "reports" / "pr.json"
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps(report), encoding="utf-8")
    return path


def _run_cli(tmp_path: Path, changed: str) -> tuple[int, str, str]:
    changed_file = tmp_path / "changed.txt"
    changed_file.write_text(changed, encoding="utf-8")
    out, err = io.StringIO(), io.StringIO()
    code = execute_eval_cli(
        [
            "check",
            "--changed-files",
            str(changed_file),
            "--baseline",
            str(BASELINE_PATH),
            "--config",
            str(CONFIG_PATH),
            "--repo",
            str(tmp_path),
        ],
        check_use_case=lambda _: _use_case(),
        stdout=out,
        stderr=err,
    )
    return code, out.getvalue(), err.getvalue()


def test_cli_not_required_without_evaluated_changes(tmp_path: Path) -> None:
    code, out, _ = _run_cli(tmp_path, "docs/EVALUATION.md\n")
    assert code == 0
    assert out.startswith("EVALUATION_NOT_REQUIRED")


def test_cli_fails_without_report(tmp_path: Path) -> None:
    code, out, _ = _run_cli(tmp_path, "src/easyoptics/bootstrap.py\n")
    assert code == 1
    assert "EVALUATION_CHECK_FAILED" in out
    assert "--repetitions 1" in out


def test_cli_fails_with_invalid_report(tmp_path: Path) -> None:
    path = _write_report(tmp_path, [])
    code, out, _ = _run_cli(tmp_path, "uv.lock\n")
    assert code == 1
    assert "must be a JSON object" in out
    path.write_text("{", encoding="utf-8")
    code, out, _ = _run_cli(tmp_path, "uv.lock\n")
    assert code == 1
    assert "not valid JSON" in out


def test_cli_passes_and_fails_on_rules(tmp_path: Path) -> None:
    report = _report_like(_baseline())
    path = _write_report(tmp_path, report)
    code, out, _ = _run_cli(tmp_path, "src/easyoptics/bootstrap.py\n")
    assert (code, out) == (0, "EVALUATION_CHECK_PASSED\n")

    report["input_fingerprint"]["paths"]["eval/golden"] = "stale"
    report["metrics"]["retrieval"]["total"]["hit_rate"] = 0.5
    path.write_text(json.dumps(report), encoding="utf-8")
    code, out, _ = _run_cli(tmp_path, "src/easyoptics/bootstrap.py\n")
    assert code == 1
    assert "eval/golden" in out
    assert "rule 1" in out


def test_cli_reports_unreadable_baseline(tmp_path: Path) -> None:
    changed_file = tmp_path / "changed.txt"
    changed_file.write_text("uv.lock\n", encoding="utf-8")
    err = io.StringIO()
    code = execute_eval_cli(
        [
            "check",
            "--changed-files",
            str(changed_file),
            "--baseline",
            str(tmp_path / "missing.json"),
            "--config",
            str(CONFIG_PATH),
        ],
        check_use_case=lambda _: _use_case(),
        stderr=err,
    )
    assert code == 1
    assert "baseline not found" in err.getvalue()


def test_cli_check_not_configured(tmp_path: Path) -> None:
    changed_file = tmp_path / "changed.txt"
    changed_file.write_text("", encoding="utf-8")
    err = io.StringIO()
    code = execute_eval_cli(
        [
            "check",
            "--changed-files",
            str(changed_file),
            "--baseline",
            "b",
            "--config",
            "c",
        ],
        stderr=err,
    )
    assert code == 2
