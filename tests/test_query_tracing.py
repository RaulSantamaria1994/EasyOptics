"""Local JSONL query traces: structure, hygiene and API wiring (#255, SEC-008)."""

import json
import threading
import time
from collections.abc import Callable, Iterator, Sequence
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from typing import cast

import httpx2
import pytest
import uvicorn
from fakes import FakeChunkRetriever, FakeEmbeddingModel, FakeLLMClient
from fastapi.testclient import TestClient
from test_log_hygiene import (
    ANSWER,
    CASES,
    CHUNK,
    FORBIDDEN,
    GENERATED,
    respond,
)

from easyoptics.application.answering import (
    AnswerView,
    TracedQuestionAnswerer,
    build_api_traced_question_answerer,
    query_trace_from_outcome,
)
from easyoptics.bootstrap import ApiSettings, api_server_config, load_api_settings
from easyoptics.domain.answering import (
    Abstention,
    AbstentionReason,
    AnsweredClaim,
    BlockedQuery,
    GeneratedAnswer,
    OutOfScopeRequest,
)
from easyoptics.domain.embeddings import EmbeddingModelInfo
from easyoptics.domain.evaluation import CitedReference, ResponseType, RetrievedChunk
from easyoptics.domain.llm import ChatMessage, TokenUsage
from easyoptics.domain.personal_data import PersonalDataKind
from easyoptics.domain.query_trace import (
    QueryTrace,
    TracedSource,
    traced_source_from_chunk,
)
from easyoptics.infrastructure.jsonl_query_trace_recorder import (
    JsonlQueryTraceRecorder,
    _trace_payload,
)
from easyoptics.infrastructure.pattern_personal_data import (
    PatternPersonalDataDetector,
)
from easyoptics.infrastructure.rule_injection import RuleInjectionDetector
from easyoptics.infrastructure.rule_out_of_scope import RuleOutOfScopeDetector
from easyoptics.presentation.api import QuestionAnswerer, create_app

TRACE_FILE = "queries.jsonl"
NO_TRACE_KEYS = frozenset(
    {"question", "answer", "content", "claims", "detail", "password", "postgresql"}
)


class MemoryRecorder:
    """In-memory `QueryTraceRecorder` for unit tests."""

    def __init__(self) -> None:
        self.traces: list[QueryTrace] = []

    def record(self, trace: QueryTrace) -> None:
        self.traces.append(trace)


def read_trace_lines(trace_dir: Path) -> list[dict[str, object]]:
    """Parse every JSON line under `trace_dir/queries.jsonl`."""
    path = trace_dir / TRACE_FILE
    if not path.is_file():
        return []
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def trace_text(trace_dir: Path) -> str:
    """Full text of the trace file for forbidden-substring checks."""
    path = trace_dir / TRACE_FILE
    return path.read_text(encoding="utf-8") if path.is_file() else ""


def assert_trace_clean(text: str) -> None:
    leaked = [value for value in FORBIDDEN if value in text]
    assert leaked == [], f"traces contain {leaked}"


def assert_no_sensitive_keys(payload: object) -> None:
    if isinstance(payload, dict):
        for key, value in payload.items():
            assert key not in NO_TRACE_KEYS, f"unexpected key {key!r}"
            assert_no_sensitive_keys(value)
    elif isinstance(payload, list):
        for item in payload:
            assert_no_sensitive_keys(item)


def wired_traced_answerer(
    trace_dir: Path,
    *,
    chunks: Sequence[RetrievedChunk] = (CHUNK,),
    responder: Callable[[Sequence[ChatMessage], int, float], str] = respond,
) -> tuple[QuestionAnswerer, Callable[[], None]]:
    """Build the traced API answerer used in hygiene tests."""
    recorder = JsonlQueryTraceRecorder(trace_dir)
    embedding = FakeEmbeddingModel()
    answerer, record_rejected = build_api_traced_question_answerer(
        recorder,
        FakeChunkRetriever(list(chunks)),
        FakeLLMClient(responder=responder),
        personal_data_detector=PatternPersonalDataDetector(),
        out_of_scope_detector=RuleOutOfScopeDetector(),
        injection_detector=RuleInjectionDetector(),
        embedding_info=embedding.model_info,
    )
    return answerer, record_rejected


def serve_traced(
    trace_dir: Path,
    *,
    chunks: Sequence[RetrievedChunk] = (CHUNK,),
) -> Iterator[tuple[int, Callable[[], None] | None]]:
    """Serve a traced answerer like `test_log_hygiene.serve`."""
    answerer, record_rejected = wired_traced_answerer(trace_dir, chunks=chunks)
    settings = load_api_settings({})
    config = api_server_config(
        ApiSettings(host=settings.host, port=0),
        answerer,
        record_rejected_request=record_rejected,
    )
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    deadline = time.monotonic() + 10
    while not server.started:
        if not thread.is_alive() or time.monotonic() > deadline:
            pytest.fail("The API server did not start.")
        time.sleep(0.05)
    try:
        yield server.servers[0].sockets[0].getsockname()[1], record_rejected
    finally:
        server.should_exit = True
        thread.join(timeout=10)


class BrokenTracedAnswerer:
    """Records a minimal trace, then returns a view that fails the API schema."""

    def __init__(self, trace_dir: Path) -> None:
        self._recorder = JsonlQueryTraceRecorder(trace_dir)

    def ask(self, question: str) -> AnswerView:
        del question
        self._recorder.record(QueryTrace(recorded_at=datetime.now(UTC)))
        view = SimpleNamespace(
            response_type=SimpleNamespace(value=GENERATED),
            notice="Aviso.",
            answer=GENERATED,
            claims=(),
            ai_marking=SimpleNamespace(
                ai_generated=True, system="EasyOptics", model="m", prompt_version="v"
            ),
        )
        return cast(AnswerView, view)


def test_traced_source_omits_chunk_body_text() -> None:
    chunk = RetrievedChunk(
        source_id="guia-1",
        section_path=("S",),
        page_start=1,
        page_end=2,
        content="Texto del fragmento que no debe salir.",
    )
    source = traced_source_from_chunk(chunk)
    assert source == TracedSource(
        source_id="guia-1",
        section_path=("S",),
        page_start=1,
        page_end=2,
    )
    serialized = json.dumps(
        _trace_payload(QueryTrace(recorded_at=datetime.now(UTC), sources=(source,)))
    )
    assert "Texto del fragmento" not in serialized
    assert "content" not in serialized


def test_query_trace_payload_omits_absent_fields() -> None:
    payload = _trace_payload(QueryTrace.rejected_request(datetime.now(UTC)))
    assert set(payload.keys()) == {"recorded_at"}
    blocked = _trace_payload(
        QueryTrace(
            recorded_at=datetime.now(UTC),
            response_type=ResponseType.BLOCKED_PERSONAL_DATA,
        )
    )
    assert blocked == {
        "recorded_at": blocked["recorded_at"],
        "response_type": "blocked_personal_data",
    }


def test_jsonl_recorder_writes_under_given_directory(tmp_path: Path) -> None:
    recorder = JsonlQueryTraceRecorder(tmp_path)
    recorder.record(QueryTrace.rejected_request(datetime(2026, 1, 1, tzinfo=UTC)))
    path = tmp_path / TRACE_FILE
    assert path.is_file()
    line = json.loads(path.read_text(encoding="utf-8").strip())
    assert line["recorded_at"].startswith("2026-01-01")


def test_default_trace_path_is_data_traces_queries_jsonl() -> None:
    recorder = JsonlQueryTraceRecorder(Path("data/traces"))
    assert recorder._path == Path("data/traces") / TRACE_FILE


def test_recorder_appends_without_deleting(tmp_path: Path) -> None:
    recorder = JsonlQueryTraceRecorder(tmp_path)
    first = QueryTrace(
        recorded_at=datetime(2026, 1, 1, tzinfo=UTC),
        response_type=ResponseType.OUT_OF_SCOPE,
    )
    second = QueryTrace(
        recorded_at=datetime(2026, 1, 2, tzinfo=UTC),
        response_type=ResponseType.BLOCKED_PERSONAL_DATA,
    )
    recorder.record(first)
    recorder.record(second)
    lines = read_trace_lines(tmp_path)
    assert len(lines) == 2
    assert lines[0]["response_type"] == "out_of_scope"
    assert lines[1]["response_type"] == "blocked_personal_data"


def test_query_trace_from_outcome_blocked_has_no_step_fields() -> None:
    from easyoptics.application.answering import (
        _GenerationMeasurement,
        _RetrievalMeasurement,
    )

    trace = query_trace_from_outcome(
        BlockedQuery(kinds=frozenset({PersonalDataKind.NATIONAL_ID})),
        recorded_at=datetime.now(UTC),
        embedding_info=EmbeddingModelInfo("p", "emb", "1", 4),
        retrieval=_RetrievalMeasurement(),
        generation=_GenerationMeasurement(),
    )
    payload = _trace_payload(trace)
    assert payload["response_type"] == "blocked_personal_data"
    assert "sources" not in payload
    assert "models" not in payload
    assert "tokens" not in payload
    assert "latency_ms" not in payload


def test_traced_answerer_records_from_outcome(tmp_path: Path) -> None:
    recorder = MemoryRecorder()
    embedding = FakeEmbeddingModel().model_info
    from easyoptics.application.answering import (
        _GenerationMeasurement,
        _RetrievalMeasurement,
        build_traced_answer_question_use_case,
    )

    retrieval = _RetrievalMeasurement()
    generation = _GenerationMeasurement()
    use_case = build_traced_answer_question_use_case(
        FakeChunkRetriever([CHUNK]),
        FakeLLMClient(responses=[ANSWER]),
        personal_data_detector=PatternPersonalDataDetector(),
        out_of_scope_detector=RuleOutOfScopeDetector(),
        injection_detector=RuleInjectionDetector(),
        embedding_info=embedding,
        retrieval=retrieval,
        generation=generation,
    )
    answerer = TracedQuestionAnswerer(
        use_case,
        recorder,
        embedding_info=embedding,
        retrieval=retrieval,
        generation=generation,
        now=lambda: datetime(2026, 6, 1, 12, 0, tzinfo=UTC),
    )
    answerer.ask("¿Qué dice la guía?")
    assert len(recorder.traces) == 1
    payload = _trace_payload(recorder.traces[0])
    assert payload["response_type"] == "answer_with_citations"


def test_answer_trace_records_sources_models_type_tokens_and_latency(
    tmp_path: Path,
) -> None:
    answerer, _ = wired_traced_answerer(tmp_path)
    client = TestClient(create_app(answerer))
    response = client.post(
        "/questions", json={"question": "¿Qué dice IMI sobre la atropina?"}
    )
    assert response.status_code == 200
    lines = read_trace_lines(tmp_path)
    assert len(lines) == 1
    row = lines[0]
    assert row["response_type"] == "answer_with_citations"
    sources = cast(list[dict[str, object]], row["sources"])
    source = sources[0]
    assert source["source_id"] == "guia-1"
    assert "content" not in json.dumps(row)
    models = cast(dict[str, object], row["models"])
    embedding = cast(dict[str, str], models["embedding"])
    assert embedding["name"] == "deterministic-hash"
    assert models["generation"] == "fake-llm"
    tokens = cast(dict[str, dict[str, int]], row["tokens"])["generation"]
    assert tokens["input_tokens"] >= 0
    assert tokens["output_tokens"] >= 0
    latency = cast(dict[str, float], row["latency_ms"])
    assert latency["retrieval"] >= 0.0
    assert latency["generation"] >= 0.0
    assert_no_sensitive_keys(row)


def test_abstention_trace_records_reason(tmp_path: Path) -> None:
    answerer, _ = wired_traced_answerer(tmp_path, chunks=())
    client = TestClient(create_app(answerer))
    response = client.post("/questions", json={"question": "¿Qué dice TFOS?"})
    assert response.status_code == 200
    assert response.json()["type"] == "abstention"
    row = read_trace_lines(tmp_path)[0]
    assert row["response_type"] == "abstention"
    assert row["abstention_reason"] == AbstentionReason.NO_FRAGMENTS.value
    assert "sources" not in row
    assert "tokens" not in row
    latency = cast(dict[str, float], row.get("latency_ms", {}))
    assert "generation" not in latency


def test_rejected_request_trace_has_no_response_type(tmp_path: Path) -> None:
    answerer, record_rejected = wired_traced_answerer(tmp_path)
    client = TestClient(create_app(answerer, record_rejected_request=record_rejected))
    too_long = "x" * 1001
    response = client.post("/questions", json={"question": too_long})
    assert response.status_code == 422
    row = read_trace_lines(tmp_path)[0]
    assert "response_type" not in row
    assert "sources" not in row
    assert "models" not in row
    assert "tokens" not in row
    assert "latency_ms" not in row


def test_rejected_request_keeps_422_if_recording_fails() -> None:
    class UnusedAnswerer:
        def ask(self, question: str) -> AnswerView:
            raise AssertionError("422 must not call the answerer")

    def boom() -> None:
        raise OSError("cannot write trace")

    client = TestClient(create_app(UnusedAnswerer(), record_rejected_request=boom))
    response = client.post("/questions", json={"question": "x" * 1001})
    assert response.status_code == 422
    assert response.json()["detail"][0]["type"] == "string_too_long"


def test_hygiene_cases_leave_nothing_in_the_traces(tmp_path: Path) -> None:
    statuses = []
    for port, _ in serve_traced(tmp_path):
        for body in CASES:
            response = httpx2.post(f"http://127.0.0.1:{port}/questions", json=body)
            statuses.append(response.status_code)
    assert statuses == [200, 200, 200, 200, 200, 422, 422, 503]
    lines = read_trace_lines(tmp_path)
    assert len(lines) == len(CASES)
    assert_trace_clean(trace_text(tmp_path))
    for row in lines:
        assert_no_sensitive_keys(row)
    blocked = next(
        row for row in lines if row.get("response_type") == "blocked_personal_data"
    )
    assert "sources" not in blocked
    assert "models" not in blocked
    assert "tokens" not in blocked
    assert "latency_ms" not in blocked
    validation_traces = [row for row in lines if set(row.keys()) == {"recorded_at"}]
    assert len(validation_traces) == 2
    error_line = lines[-1]
    assert "response_type" not in error_line
    assert "sources" in error_line
    error_latency = cast(dict[str, float], error_line["latency_ms"])
    assert error_latency["retrieval"] >= 0.0
    assert "generation" not in error_latency


def test_output_schema_failure_trace_has_no_generated_text(
    tmp_path: Path,
) -> None:
    answerer = BrokenTracedAnswerer(tmp_path)
    client = TestClient(create_app(answerer))
    response = client.post("/questions", json={"question": "¿X?"})
    assert response.status_code == 503
    assert response.json() == {"detail": "service unavailable"}
    assert len(read_trace_lines(tmp_path)) == 1
    assert_trace_clean(trace_text(tmp_path))


def test_health_does_not_write_trace_line(tmp_path: Path) -> None:
    answerer, record_rejected = wired_traced_answerer(tmp_path)
    client = TestClient(create_app(answerer, record_rejected_request=record_rejected))
    assert client.get("/health").status_code == 200
    assert read_trace_lines(tmp_path) == []


def test_abstention_outcome_fields_in_unit_query_trace() -> None:
    from easyoptics.application.answering import (
        _GenerationMeasurement,
        _RetrievalMeasurement,
    )

    outcome = Abstention(
        reason=AbstentionReason.NO_FRAGMENTS,
        retrieved=(),
        model=None,
        usage=None,
    )
    trace = query_trace_from_outcome(
        outcome,
        recorded_at=datetime.now(UTC),
        embedding_info=None,
        retrieval=_RetrievalMeasurement(
            attempted=True, chunks=(CHUNK,), latency_ms=1.0
        ),
        generation=_GenerationMeasurement(),
    )
    payload = _trace_payload(trace)
    assert payload["response_type"] == "abstention"
    assert payload["abstention_reason"] == "no_fragments"
    assert "sources" not in payload
    assert payload["latency_ms"] == {"retrieval": 1.0}


def test_abstention_with_retrieved_chunks_includes_sources_in_trace() -> None:
    from easyoptics.application.answering import (
        _GenerationMeasurement,
        _RetrievalMeasurement,
    )

    outcome = Abstention(
        reason=AbstentionReason.INVALID_OUTPUT,
        retrieved=(CHUNK,),
        model="fake-llm",
        usage=TokenUsage(input_tokens=1, output_tokens=1, cost_usd=0.0),
    )
    trace = query_trace_from_outcome(
        outcome,
        recorded_at=datetime.now(UTC),
        embedding_info=FakeEmbeddingModel().model_info,
        retrieval=_RetrievalMeasurement(attempted=True, latency_ms=2.0),
        generation=_GenerationMeasurement(attempted=True, latency_ms=3.0),
    )
    payload = _trace_payload(trace)
    assert len(cast(list[object], payload["sources"])) == 1
    assert payload["latency_ms"] == {"retrieval": 2.0, "generation": 3.0}


def test_generated_answer_trace_excludes_verbatim_answer_text() -> None:
    from easyoptics.application.answering import (
        _GenerationMeasurement,
        _RetrievalMeasurement,
    )

    secret_answer = f"respuesta-{GENERATED}"
    citation = CitedReference(
        source_id=CHUNK.source_id,
        section_path=CHUNK.section_path,
        page_start=CHUNK.page_start,
        page_end=CHUNK.page_end,
    )
    outcome = GeneratedAnswer(
        claims=(AnsweredClaim(text=secret_answer, citations=(citation,)),),
        retrieved=(CHUNK,),
        model="fake-llm",
        usage=TokenUsage(input_tokens=1, output_tokens=2, cost_usd=0.0),
        prompt_version="v",
    )
    trace = query_trace_from_outcome(
        outcome,
        recorded_at=datetime.now(UTC),
        embedding_info=FakeEmbeddingModel().model_info,
        retrieval=_RetrievalMeasurement(attempted=True, latency_ms=0.0),
        generation=_GenerationMeasurement(attempted=True, latency_ms=0.0),
    )
    serialized = json.dumps(_trace_payload(trace))
    assert secret_answer not in serialized
    assert GENERATED not in serialized


def test_out_of_scope_trace_has_metadata_only() -> None:
    from easyoptics.application.answering import (
        _GenerationMeasurement,
        _RetrievalMeasurement,
    )

    trace = query_trace_from_outcome(
        OutOfScopeRequest(),
        recorded_at=datetime.now(UTC),
        embedding_info=FakeEmbeddingModel().model_info,
        retrieval=_RetrievalMeasurement(attempted=True),
        generation=_GenerationMeasurement(attempted=True),
    )
    payload = _trace_payload(trace)
    assert payload["response_type"] == "out_of_scope"
    assert "sources" not in payload
    assert "models" not in payload
    assert "tokens" not in payload
    assert "latency_ms" not in payload
