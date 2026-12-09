"""Loader for `eval/regression.yaml` (`docs/EVALUATION.md` section 6, #143)."""

from pathlib import Path
from typing import Any

import yaml

from easyoptics.domain.evaluation import RegressionConfig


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
    )


def load_regression_config(path: Path) -> RegressionConfig:
    """Read and parse a regression config file."""
    return parse_regression_config(path.read_text(encoding="utf-8"))
