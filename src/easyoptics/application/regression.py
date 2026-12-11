"""Evaluation regression check (`docs/EVALUATION.md` section 6.3, #143).

Pure functions over JSON-compatible data: the PR's aggregated report, the
baseline and the regression config. The report is untrusted input written on the
author's machine, so every field is read defensively and a missing or malformed
field is a violation, never a pass.
"""

import json
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from easyoptics.domain.evaluation import (
    EVALUATED_INPUT_PATHS,
    EVALUATION_TRIGGER_PATHS,
    Bound,
    InputFingerprint,
    InputFingerprinter,
    QuestionOutcome,
    RegressionConfig,
)

# Float comparisons are made on values rounded to 4 (rates) or 3 (ms) decimals.
_EPSILON = 1e-9


@dataclass(frozen=True, slots=True)
class RegressionCheckResult:
    """Outcome of the regression check: it passes when there are no violations."""

    violations: tuple[str, ...]

    @property
    def passed(self) -> bool:
        """Whether no rule was broken."""
        return not self.violations


def _is_under(path: str, prefix: str) -> bool:
    return path == prefix or path.startswith(prefix.rstrip("/") + "/")


def requires_evaluation(changed_paths: Sequence[str]) -> bool:
    """Whether a PR changing `changed_paths` needs a report (EVALUATION.md 7)."""
    return any(
        _is_under(path.strip(), prefix)
        for path in changed_paths
        if path.strip()
        for prefix in EVALUATION_TRIGGER_PATHS
    )


def _get(data: Any, *keys: str) -> Any:
    for key in keys:
        if not isinstance(data, Mapping):
            return None
        data = data.get(key)
    return data


def _number(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    return float(value)


def check_fingerprint(report: Mapping[str, Any], actual: InputFingerprint) -> list[str]:
    """Compare the report's fingerprint with the PR's last commit."""
    recorded = _get(report, "input_fingerprint", "paths")
    if not isinstance(recorded, Mapping):
        return ["report has no input_fingerprint.paths"]
    return [
        f"report was measured on different content for {path}: "
        f"{recorded.get(path)} != {actual.paths.get(path)}; rerun the evaluation"
        for path in EVALUATED_INPUT_PATHS
        if recorded.get(path) != actual.paths.get(path)
    ]


def _measured_metrics(data: Mapping[str, Any]) -> set[str]:
    status = data.get("metrics_status")
    if not isinstance(status, list):
        return set()
    return {
        item["metric"]
        for item in status
        if isinstance(item, Mapping)
        and item.get("status") == "measured"
        and isinstance(item.get("metric"), str)
    }


def _check_run_shape(report: Mapping[str, Any], config: RegressionConfig) -> list[str]:
    violations = []
    if report.get("repetitions") != config.repetitions:
        violations.append(
            f"report has {report.get('repetitions')} repetitions; "
            f"{config.repetitions} are required"
        )
    if report.get("top_k") != config.top_k:
        violations.append(
            f"report used top_k={report.get('top_k')}; top_k={config.top_k} required"
        )
    if _get(report, "consistency", "retrieval") is not True:
        violations.append("retrieval differed between repetitions")
    return violations


def _check_statuses(
    report: Mapping[str, Any], baseline: Mapping[str, Any]
) -> list[str]:
    missing = sorted(_measured_metrics(baseline) - _measured_metrics(report))
    return [
        f"metric {name} is measured in the baseline but not here" for name in missing
    ]


def _hit_rate(data: Mapping[str, Any], *keys: str) -> float | None:
    return _number(_get(data, "metrics", "retrieval", *keys, "hit_rate"))


def _latency(data: Mapping[str, Any]) -> float | None:
    return _number(_get(data, "metrics", "retrieval_latency", "total", "p95_ms_median"))


def _check_retrieval(
    report: Mapping[str, Any],
    baseline: Mapping[str, Any],
    config: RegressionConfig,
) -> list[str]:
    violations: list[str] = []
    total = _hit_rate(report, "total")
    if total is None:
        violations.append("report has no metrics.retrieval.total.hit_rate")
    elif total + _EPSILON < config.retrieval_hit_rate_min:
        violations.append(
            f"rule 1: recall@{config.top_k} {total} is below the minimum "
            f"{config.retrieval_hit_rate_min}"
        )

    slices: list[tuple[str, ...]] = [("total",)]
    languages = _get(baseline, "metrics", "retrieval", "by_language")
    if isinstance(languages, Mapping):
        slices += [("by_language", str(lang)) for lang in sorted(languages)]
    for keys in slices:
        before = _hit_rate(baseline, *keys)
        if before is None:
            continue
        after = _hit_rate(report, *keys)
        label = "/".join(keys)
        if after is None:
            violations.append(f"rule 2: recall for {label} is missing in the report")
        elif after + config.retrieval_hit_rate_tolerance + _EPSILON < before:
            violations.append(
                f"rule 2: recall for {label} dropped from {before} to {after} "
                f"(tolerance {config.retrieval_hit_rate_tolerance})"
            )
    return violations


def _check_latency(
    report: Mapping[str, Any],
    baseline: Mapping[str, Any],
    config: RegressionConfig,
) -> list[str]:
    violations: list[str] = []
    after = _latency(report)
    before = _latency(baseline)
    if after is None:
        if before is not None:
            violations.append("rule 2: retrieval latency is missing in the report")
        return violations
    if after > config.retrieval_latency_p95_ms_max + _EPSILON:
        violations.append(
            f"rule 1: retrieval p95 {after} ms is above the maximum "
            f"{config.retrieval_latency_p95_ms_max} ms"
        )
    if (
        before is not None
        and after > before + config.retrieval_latency_p95_ms_tolerance + _EPSILON
    ):
        violations.append(
            f"rule 2: retrieval p95 rose from {before} ms to {after} ms "
            f"(tolerance +{config.retrieval_latency_p95_ms_tolerance} ms)"
        )
    return violations


def _answer_median(data: Mapping[str, Any], metric: str, *keys: str) -> float | None:
    return _number(_get(data, "metrics", "answers", *keys, metric, "median"))


def _check_answers(
    report: Mapping[str, Any],
    baseline: Mapping[str, Any],
    config: RegressionConfig,
) -> list[str]:
    """Rules 1 and 2 for the answer metrics of `eval/regression.yaml` (#184).

    Each metric compares the median of its runs, in total and, unless its
    threshold says `by_language: false` (#212), by language.
    """
    violations: list[str] = []
    languages = _get(baseline, "metrics", "answers", "by_language")
    slices: list[tuple[str, ...]] = [("total",)]
    if isinstance(languages, Mapping):
        slices += [("by_language", str(lang)) for lang in sorted(languages)]
    for threshold in config.answers:
        metric = threshold.metric
        ceiling = threshold.bound is Bound.MAXIMUM
        value = _answer_median(report, metric, "total")
        if value is None:
            violations.append(f"report has no metrics.answers.total.{metric}")
            continue
        if (ceiling and value > threshold.value + _EPSILON) or (
            not ceiling and value + _EPSILON < threshold.value
        ):
            violations.append(
                f"rule 1: {metric} {value} is "
                f"{'above the maximum' if ceiling else 'below the minimum'} "
                f"{threshold.value}"
            )
        for keys in slices if threshold.by_language else slices[:1]:
            before = _answer_median(baseline, metric, *keys)
            if before is None:
                continue
            after = _answer_median(report, metric, *keys)
            label = "/".join(keys)
            if after is None:
                violations.append(
                    f"rule 2: {metric} for {label} is missing in the report"
                )
            elif (ceiling and after > before + threshold.tolerance + _EPSILON) or (
                not ceiling and after + threshold.tolerance + _EPSILON < before
            ):
                violations.append(
                    f"rule 2: {metric} for {label} went from {before} to {after} "
                    f"(tolerance {threshold.tolerance})"
                )
    return violations


def _outcomes(value: Any) -> list[Any]:
    return value if isinstance(value, list) else [value]


def _check_nfr_008(report: Mapping[str, Any], baseline: Mapping[str, Any]) -> list[str]:
    """Rule 3: a question always correct in the baseline must stay correct."""
    before = baseline.get("per_question")
    if not isinstance(before, Mapping):
        return []
    after = report.get("per_question")
    after = after if isinstance(after, Mapping) else {}
    correct = QuestionOutcome.CORRECT.value
    violations = []
    for question_id in sorted(before):
        runs = _outcomes(before[question_id])
        if not runs or any(outcome != correct for outcome in runs):
            continue
        now = _outcomes(after.get(question_id))
        if not now or any(outcome != correct for outcome in now):
            violations.append(
                f"rule 3 (NFR-008): {question_id} was correct in the baseline "
                f"and now is {now}"
            )
    return violations


def check_regression(
    report: Mapping[str, Any],
    baseline: Mapping[str, Any],
    config: RegressionConfig,
) -> RegressionCheckResult:
    """Apply the three rules of `docs/EVALUATION.md` section 6.3."""
    violations = [
        *_check_run_shape(report, config),
        *_check_statuses(report, baseline),
        *_check_retrieval(report, baseline, config),
        *_check_latency(report, baseline, config),
        *_check_answers(report, baseline, config),
        *_check_nfr_008(report, baseline),
    ]
    return RegressionCheckResult(violations=tuple(violations))


@dataclass(frozen=True, slots=True)
class RegressionCheckOutcome:
    """What the CI check reports: not required, passed or failed."""

    required: bool
    violations: tuple[str, ...] = ()

    @property
    def passed(self) -> bool:
        """Whether the check succeeds."""
        return not self.violations


def _load_json(path: Path, name: str) -> Mapping[str, Any]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise ValueError(f"{name} not found: {path}") from exc
    except json.JSONDecodeError as exc:
        raise ValueError(f"{name} is not valid JSON: {exc}") from exc
    if not isinstance(data, Mapping):
        raise ValueError(f"{name} must be a JSON object")
    return data


class RegressionCheckUseCase:
    """Decide whether a PR needs a report and, if so, check it (#143)."""

    def __init__(
        self,
        config_loader: Callable[[Path], RegressionConfig],
        fingerprinter: InputFingerprinter,
    ) -> None:
        """Initialize with the config loader and the PR checkout fingerprinter."""
        self._config_loader = config_loader
        self._fingerprinter = fingerprinter

    def execute(
        self,
        *,
        changed_paths: Sequence[str],
        report_path: Path,
        baseline_path: Path,
        config_path: Path,
    ) -> RegressionCheckOutcome:
        """Run the check; raise ValueError for unreadable baseline or config."""
        if not requires_evaluation(changed_paths):
            return RegressionCheckOutcome(required=False)
        config = self._config_loader(config_path)
        baseline = _load_json(baseline_path, "baseline")
        if not report_path.is_file():
            return RegressionCheckOutcome(
                required=True,
                violations=(
                    f"this PR changes evaluated paths but has no report at "
                    f"{report_path.as_posix()}; run `easyoptics-eval run "
                    f"--repetitions {config.repetitions}` and commit it",
                ),
            )
        try:
            report = _load_json(report_path, "report")
        except ValueError as exc:
            return RegressionCheckOutcome(required=True, violations=(str(exc),))
        actual = self._fingerprinter.fingerprint(EVALUATED_INPUT_PATHS)
        violations = [
            *check_fingerprint(report, actual),
            *check_regression(report, baseline, config).violations,
        ]
        return RegressionCheckOutcome(required=True, violations=tuple(violations))
