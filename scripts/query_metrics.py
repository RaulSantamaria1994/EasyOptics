"""Compute operational metrics from the local query traces (HU-008-03).

Reads `data/traces/queries.jsonl` (or the path given) and writes the metrics as
JSON on stdout. It only reads: it creates, changes and deletes nothing, and the
traces hold no question or answer text (SEC-008), so neither does the output.
Lines written before `status` existed are not measured, only counted: their
outcome cannot be deduced. Exit code 0 on success, 1 when the file is missing
or a line is invalid.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Iterable, Mapping, Sequence
from pathlib import Path

from easyoptics.application.evaluation import nearest_rank_p95
from easyoptics.domain.query_trace import RequestStatus

DEFAULT_TRACES_PATH = Path("data/traces/queries.jsonl")
_STEPS = ("retrieval", "generation")


class InvalidTraceLine(ValueError):
    """A trace line that is not a JSON object or has an unknown status."""

    def __init__(self, line_number: int) -> None:
        """Keep the 1-based `line_number`; the line content is never copied."""
        super().__init__(f"invalid trace line {line_number}")
        self.line_number = line_number


def _number(value: object) -> float | None:
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    return float(value)


def _token_sum(records: Iterable[Mapping[str, object]], key: str) -> int:
    total = 0
    for record in records:
        tokens = record.get("tokens")
        generation = tokens.get("generation") if isinstance(tokens, dict) else None
        value = generation.get(key) if isinstance(generation, dict) else None
        if isinstance(value, int) and not isinstance(value, bool):
            total += value
    return total


def _step_latencies(records: Iterable[Mapping[str, object]], step: str) -> list[float]:
    values: list[float] = []
    for record in records:
        latency = record.get("latency_ms")
        value = _number(latency.get(step)) if isinstance(latency, dict) else None
        if value is not None:
            values.append(value)
    return values


def compute_metrics(lines: Iterable[str]) -> dict[str, object]:
    """Return the metrics of the raw JSONL `lines`.

    Raises `InvalidTraceLine` for a line that is not a JSON object, or whose
    `status` is not a known `RequestStatus`. A line without `status` is only
    counted in `lines_without_status`.
    """
    known = {status.value for status in RequestStatus}
    measured: list[dict[str, object]] = []
    without_status = 0
    for number, line in enumerate(lines, start=1):
        if not line.strip():
            continue
        try:
            record = json.loads(line)
        except json.JSONDecodeError:
            raise InvalidTraceLine(number) from None
        if not isinstance(record, dict):
            raise InvalidTraceLine(number)
        if "status" not in record:
            without_status += 1
            continue
        status = record["status"]
        if not isinstance(status, str) or status not in known:
            raise InvalidTraceLine(number)
        measured.append(record)

    def abstentions(reason: str) -> int:
        return sum(
            1 for record in measured if record.get("abstention_reason") == reason
        )

    latency_ms: dict[str, object] = {}
    for step in _STEPS:
        values = _step_latencies(measured, step)
        latency_ms[step] = {"samples": len(values), "p95": nearest_rank_p95(values)}
    return {
        "requests": len(measured),
        "errors": sum(
            1 for record in measured if record["status"] == RequestStatus.FAILED
        ),
        "limits": {
            "question_too_long": sum(
                1
                for record in measured
                if record["status"] == RequestStatus.QUESTION_TOO_LONG
            ),
            "output_limit": abstentions("output_limit"),
            "cost_limit": abstentions("cost_limit"),
        },
        "latency_ms": latency_ms,
        "tokens": {
            "input": _token_sum(measured, "input_tokens"),
            "output": _token_sum(measured, "output_tokens"),
        },
        "lines_without_status": without_status,
    }


def main(argv: Sequence[str] | None = None) -> int:
    """Read the traces, print the metrics as JSON and return the exit code."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", nargs="?", type=Path, default=DEFAULT_TRACES_PATH)
    args = parser.parse_args(argv)
    path: Path = args.path
    if not path.is_file():
        print(f"error: traces file not found: {path}", file=sys.stderr)
        return 1
    try:
        with path.open(encoding="utf-8") as handle:
            metrics = compute_metrics(handle)
    except InvalidTraceLine as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    except (OSError, UnicodeDecodeError):
        print(f"error: cannot read traces file: {path}", file=sys.stderr)
        return 1
    print(json.dumps(metrics, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
