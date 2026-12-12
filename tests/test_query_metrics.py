"""Metrics computed from the local query traces (HU-008-03, RF-03, RF-04)."""

import json
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path

import httpx2
import pytest
from query_metrics import InvalidTraceLine, compute_metrics, main
from test_log_hygiene import CASES, FORBIDDEN
from test_query_tracing import read_trace_lines, serve_traced

from easyoptics.domain.answering import AbstentionReason
from easyoptics.domain.evaluation import ResponseType
from easyoptics.domain.query_trace import QueryTrace, RequestStatus
from easyoptics.infrastructure.jsonl_query_trace_recorder import _trace_payload

NOW = datetime(2026, 12, 12, tzinfo=UTC)
SENTINEL = "CONTENIDO-CENTINELA"


def line(trace: QueryTrace) -> str:
    """Serialize `trace` exactly as the recorder writes it."""
    return json.dumps(_trace_payload(trace))


def answered() -> QueryTrace:
    return QueryTrace(
        recorded_at=NOW,
        status=RequestStatus.COMPLETED,
        response_type=ResponseType.ANSWER_WITH_CITATIONS,
        input_tokens=100,
        output_tokens=50,
        retrieval_latency_ms=10.0,
        generation_latency_ms=20.0,
    )


def abstained(reason: AbstentionReason, *, generated: bool) -> QueryTrace:
    return QueryTrace(
        recorded_at=NOW,
        status=RequestStatus.COMPLETED,
        response_type=ResponseType.ABSTENTION,
        abstention_reason=reason,
        input_tokens=7 if generated else None,
        output_tokens=3 if generated else None,
        retrieval_latency_ms=4.0,
        generation_latency_ms=6.0 if generated else None,
    )


def failed() -> QueryTrace:
    return QueryTrace(
        recorded_at=NOW, status=RequestStatus.FAILED, retrieval_latency_ms=5.0
    )


def rejected(*, too_long: bool) -> QueryTrace:
    return QueryTrace.rejected_request(NOW, question_too_long=too_long)


# name -> (trace, errors, question_too_long, output_limit, cost_limit)
CASES_BY_METRIC = {
    "answer": (answered(), 0, 0, 0, 0),
    "failed": (failed(), 1, 0, 0, 0),
    "question_too_long": (rejected(too_long=True), 0, 1, 0, 0),
    "invalid_request": (rejected(too_long=False), 0, 0, 0, 0),
    "output_limit": (
        abstained(AbstentionReason.OUTPUT_LIMIT, generated=True),
        0,
        0,
        1,
        0,
    ),
    "cost_limit": (
        abstained(AbstentionReason.COST_LIMIT, generated=False),
        0,
        0,
        0,
        1,
    ),
    "other_abstention": (
        abstained(AbstentionReason.NO_FRAGMENTS, generated=False),
        0,
        0,
        0,
        0,
    ),
}


def counters(metrics: dict[str, object]) -> tuple[object, ...]:
    limits = metrics["limits"]
    assert isinstance(limits, dict)
    return (
        metrics["errors"],
        limits["question_too_long"],
        limits["output_limit"],
        limits["cost_limit"],
    )


@pytest.mark.parametrize("name", list(CASES_BY_METRIC))
def test_each_metric_counts_only_its_case(name: str) -> None:
    trace, errors, too_long, output_limit, cost_limit = CASES_BY_METRIC[name]
    metrics = compute_metrics([line(trace)])
    assert metrics["requests"] == 1
    assert counters(metrics) == (errors, too_long, output_limit, cost_limit)


def test_all_cases_together_count_each_metric_once() -> None:
    lines = [line(case[0]) for case in CASES_BY_METRIC.values()]
    assert compute_metrics(lines) == {
        "requests": 7,
        "errors": 1,
        "limits": {"question_too_long": 1, "output_limit": 1, "cost_limit": 1},
        "latency_ms": {
            "retrieval": {"samples": 5, "p95": 10.0},
            "generation": {"samples": 2, "p95": 20.0},
        },
        "tokens": {"input": 107, "output": 53},
        "lines_without_status": 0,
    }


def test_p95_uses_nearest_rank() -> None:
    lines = [
        line(
            QueryTrace(
                recorded_at=NOW,
                status=RequestStatus.COMPLETED,
                retrieval_latency_ms=float(value),
            )
        )
        for value in range(1, 21)
    ]
    metrics = compute_metrics(lines)
    assert metrics["latency_ms"] == {
        "retrieval": {"samples": 20, "p95": 19.0},
        "generation": {"samples": 0, "p95": None},
    }


def test_lines_without_status_are_only_counted() -> None:
    old_format = [
        json.dumps({"recorded_at": NOW.isoformat()}),
        json.dumps(
            {
                "recorded_at": NOW.isoformat(),
                "response_type": "answer_with_citations",
                "tokens": {"generation": {"input_tokens": 900, "output_tokens": 900}},
                "latency_ms": {"retrieval": 999.0, "generation": 999.0},
            }
        ),
    ]
    only_new = compute_metrics([line(answered())])
    mixed = compute_metrics([*old_format, line(answered())])
    assert mixed["lines_without_status"] == 2
    assert {**mixed, "lines_without_status": 0} == only_new


def test_empty_file() -> None:
    assert compute_metrics([]) == {
        "requests": 0,
        "errors": 0,
        "limits": {"question_too_long": 0, "output_limit": 0, "cost_limit": 0},
        "latency_ms": {
            "retrieval": {"samples": 0, "p95": None},
            "generation": {"samples": 0, "p95": None},
        },
        "tokens": {"input": 0, "output": 0},
        "lines_without_status": 0,
    }


def test_empty_file_through_main(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = tmp_path / "queries.jsonl"
    path.write_text("", encoding="utf-8")
    assert main([str(path)]) == 0
    output = json.loads(capsys.readouterr().out)
    assert output["requests"] == 0
    assert output["latency_ms"]["retrieval"] == {"samples": 0, "p95": None}


def test_missing_file(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    path = tmp_path / "absent.jsonl"
    assert main([str(path)]) == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err != ""
    assert not path.exists()


@pytest.mark.parametrize(
    "bad_line",
    [
        f"{{not json {SENTINEL}",
        json.dumps({"status": f"unknown-{SENTINEL}"}),
        json.dumps([SENTINEL]),
        json.dumps({"status": [SENTINEL]}),
        json.dumps({"status": {"valor": SENTINEL}}),
    ],
    ids=[
        "not-json",
        "unknown-status",
        "not-an-object",
        "status-is-a-list",
        "status-is-an-object",
    ],
)
def test_invalid_line_reports_only_its_number(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], bad_line: str
) -> None:
    path = tmp_path / "queries.jsonl"
    path.write_text(
        "\n".join([line(answered()), line(failed()), bad_line, line(answered())])
        + "\n",
        encoding="utf-8",
    )
    assert main([str(path)]) == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "3" in captured.err
    assert SENTINEL not in captured.err


def test_compute_metrics_raises_with_the_line_number() -> None:
    with pytest.raises(InvalidTraceLine) as raised:
        compute_metrics([line(answered()), f"{{{SENTINEL}"])
    assert raised.value.line_number == 2
    assert SENTINEL not in str(raised.value)


def test_command_only_reads(tmp_path: Path) -> None:
    path = tmp_path / "queries.jsonl"
    path.write_text(line(answered()) + "\n", encoding="utf-8")
    before = path.read_bytes()
    assert main([str(path)]) == 0
    assert path.read_bytes() == before
    assert sorted(entry.name for entry in tmp_path.iterdir()) == ["queries.jsonl"]


def test_metrics_of_hygiene_cases_have_no_query_text(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    statuses: list[int] = []
    for port, _ in serve_traced(tmp_path):
        for body in CASES:
            statuses.append(
                httpx2.post(f"http://127.0.0.1:{port}/questions", json=body).status_code
            )
    assert statuses == [200, 200, 200, 200, 200, 422, 422, 503]
    trace_file = tmp_path / "queries.jsonl"
    assert len(read_trace_lines(tmp_path)) == len(CASES)
    capsys.readouterr()  # drop the server log written while the cases ran
    assert main([str(trace_file)]) == 0
    output = capsys.readouterr().out
    metrics = json.loads(output)
    assert metrics["requests"] == len(CASES)
    assert metrics["errors"] == 1
    assert metrics["limits"]["question_too_long"] == 1
    texts: Sequence[str] = (output, trace_file.read_text(encoding="utf-8"))
    for text in texts:
        assert [value for value in FORBIDDEN if value in text] == []
