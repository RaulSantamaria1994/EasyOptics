"""Loader for `eval/regression.yaml` (`docs/EVALUATION.md` section 6, #143)."""

from pathlib import Path
from typing import Any

import yaml

from easyoptics.domain.evaluation import AnswerThreshold, Bound, RegressionConfig


def _mapping(value: Any, name: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise ValueError(f"{name} must be a mapping")
    return value


def _number(mapping: dict[str, Any], key: str, name: str) -> float:
    value = mapping.get(key)
    if isinstance(value, bool) or not isinstance(value, int | float):
        raise ValueError(f"{name}.{key} must be a number")
    return float(value)


def _integer(mapping: dict[str, Any], key: str) -> int:
    value = mapping.get(key)
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"{key} must be an integer")
    return value


def _answer_thresholds(root: dict[str, Any]) -> tuple[AnswerThreshold, ...]:
    """Parse the optional `answers` block: one bound and a tolerance each.

    `by_language: false` limits rule 2 to the total (#212).
    """
    if root.get("answers") is None:
        return ()
    answers = _mapping(root["answers"], "answers")
    thresholds = []
    for metric, raw in answers.items():
        name = f"answers.{metric}"
        entry = _mapping(raw, name)
        bounds = [bound for bound in Bound if bound.value in entry]
        keys = set(entry) - {"by_language"}
        if len(bounds) != 1 or keys != {bounds[0].value, "tolerance"}:
            raise ValueError(f"{name} needs either minimum or maximum, and a tolerance")
        by_language = entry.get("by_language", True)
        if not isinstance(by_language, bool):
            raise ValueError(f"{name}.by_language must be true or false")
        thresholds.append(
            AnswerThreshold(
                metric=str(metric),
                bound=bounds[0],
                value=_number(entry, bounds[0].value, name),
                tolerance=_number(entry, "tolerance", name),
                by_language=by_language,
            )
        )
    return tuple(thresholds)


def parse_regression_config(raw_yaml: str) -> RegressionConfig:
    """Parse the YAML text of `eval/regression.yaml`."""
    root = _mapping(yaml.safe_load(raw_yaml), "regression config")
    retrieval = _mapping(root.get("retrieval"), "retrieval")
    hit_rate = _mapping(retrieval.get("hit_rate"), "retrieval.hit_rate")
    latency = _mapping(retrieval.get("latency_p95_ms"), "retrieval.latency_p95_ms")
    return RegressionConfig(
        repetitions=_integer(root, "repetitions"),
        top_k=_integer(root, "top_k"),
        retrieval_hit_rate_min=_number(hit_rate, "minimum", "retrieval.hit_rate"),
        retrieval_hit_rate_tolerance=_number(
            hit_rate, "tolerance", "retrieval.hit_rate"
        ),
        retrieval_latency_p95_ms_max=_number(
            latency, "maximum", "retrieval.latency_p95_ms"
        ),
        retrieval_latency_p95_ms_tolerance=_number(
            latency, "tolerance", "retrieval.latency_p95_ms"
        ),
        answers=_answer_thresholds(root),
    )


def load_regression_config(path: Path) -> RegressionConfig:
    """Read and parse a regression config file."""
    return parse_regression_config(path.read_text(encoding="utf-8"))
