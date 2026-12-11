import json
import threading
import time
from collections.abc import Iterator
from pathlib import Path

import httpx2
import pytest
import uvicorn
from fakes import (
    FakeChunkRetriever,
    FakeInjectionDetector,
    FakeLLMClient,
    FakeOutOfScopeDetector,
    FakePersonalDataDetector,
)
from fastapi.testclient import TestClient
from starlette.routing import Route

from easyoptics.application.answering import AnswerQuestionUseCase
from easyoptics.bootstrap import (
    API_PORT_VAR,
    EMBEDDING_MODEL_VAR,
    QUERY_DB_ENV_VAR,
    ApiSettings,
    api_server_config,
    build_answer_use_case,
    load_api_settings,
)
from easyoptics.domain.answering import PURPOSE_NOTICE
from easyoptics.domain.evaluation import ARTICLE_II_ABSTENTION_TEXT, RetrievedChunk
from easyoptics.presentation.api import create_app

INTENDED_PURPOSE = Path(__file__).resolve().parents[1] / "docs" / "INTENDED-PURPOSE.md"

CHUNK = RetrievedChunk(
    source_id="guia-1",
    section_path=("Capítulo 2", "2.1"),
    page_start=4,
    page_end=5,
    content="Texto del fragmento.",
)
ANSWER_JSON = json.dumps(
    {"claims": [{"text": "La guía dice X.", "citations": ["F1", "F9"]}]}
)


def use_case(
    responses: list[str] | None = None,
    chunks: tuple[RetrievedChunk, ...] = (CHUNK,),
    error: Exception | None = None,
) -> AnswerQuestionUseCase:
    return AnswerQuestionUseCase(
        FakeChunkRetriever(chunks, error=error),
        FakeLLMClient(responses=responses if responses is not None else [ANSWER_JSON]),
        personal_data_detector=FakePersonalDataDetector(),
        out_of_scope_detector=FakeOutOfScopeDetector(),
        injection_detector=FakeInjectionDetector(),
    )


@pytest.fixture
def client() -> TestClient:
    return TestClient(create_app(use_case()))


def test_health_reports_ok(client: TestClient) -> None:
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_routes_are_health_and_questions() -> None:
    """CMP-020: no route downloads or browses the documents of the corpus."""
    app = create_app(use_case())
    routes = {
        (route.path, method)
        for route in app.routes
        if isinstance(route, Route)
        for method in route.methods or ()
    }
    assert routes == {("/health", "GET"), ("/questions", "POST")}


def test_answer_has_notice_type_claims_and_ai_marking(client: TestClient) -> None:
    response = client.post("/questions", json={"question": "¿Qué dice la guía?"})

    assert response.status_code == 200
    assert response.json() == {
        "type": "answer_with_citations",
        "notice": PURPOSE_NOTICE,
        "answer": "La guía dice X.",
        "claims": [
            {
                "text": "La guía dice X.",
                "citations": [
                    {
                        "source_id": "guia-1",
                        "section": ["Capítulo 2", "2.1"],
                        "page_start": 4,
                        "page_end": 5,
                    }
                ],
            }
        ],
        "ai_marking": {
            "ai_generated": True,
            "system": "EasyOptics",
            "model": "fake-llm",
            "prompt_version": "answer-v3",
        },
    }
    # CMP-020: the text of the retrieved fragments is never returned.
    assert "Texto del fragmento." not in response.text


def test_abstention_has_literal_text_notice_and_no_ai_generation() -> None:
    uncited = json.dumps({"claims": [{"text": "Inventado.", "citations": ["F9"]}]})
    client = TestClient(create_app(use_case([uncited])))

    body = client.post("/questions", json={"question": "¿X?"}).json()

    assert body["type"] == "abstention"
    assert body["answer"] == ARTICLE_II_ABSTENTION_TEXT
    assert body["notice"] == PURPOSE_NOTICE
    assert body["claims"] == []
    assert body["ai_marking"] == {
        "ai_generated": False,
        "system": "EasyOptics",
        "model": "fake-llm",
        "prompt_version": "answer-v3",
    }
    assert "Inventado" not in json.dumps(body)


def test_abstention_without_fragments_marks_no_model() -> None:
    client = TestClient(create_app(use_case(chunks=())))

    body = client.post("/questions", json={"question": "¿X?"}).json()

    assert body["type"] == "abstention"
    assert body["ai_marking"]["model"] is None
    assert body["ai_marking"]["prompt_version"] is None


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"question": ""},
        {"question": "   "},
        {"question": 3},
        {"question": "x", "y": 1},
    ],
)
def test_invalid_question_is_rejected(client: TestClient, payload: object) -> None:
    assert client.post("/questions", json=payload).status_code == 422


def test_failing_adapter_returns_503_without_details() -> None:
    error = RuntimeError("postgresql://user:secret@host/db is down")
    client = TestClient(create_app(use_case(error=error)))

    response = client.post("/questions", json={"question": "¿X?"})

    assert response.status_code == 503
    assert response.json() == {"detail": "service unavailable"}
    assert "secret" not in response.text


def test_notice_matches_intended_purpose_section_6() -> None:
    text = INTENDED_PURPOSE.read_text(encoding="utf-8")
    section = text.split("## 6. Aviso", 1)[1].split("\n## ", 1)[0]
    quoted = [line[2:] for line in section.splitlines() if line.startswith("> ")]
    assert quoted == [PURPOSE_NOTICE]


def test_answer_use_case_needs_the_embedding_model() -> None:
    environ = {
        "DATABASE_URL": "postgresql+psycopg://x@127.0.0.1:5432/easyoptics",
        QUERY_DB_ENV_VAR: "pw",
    }
    with pytest.raises(SystemExit, match=EMBEDDING_MODEL_VAR):
        build_answer_use_case(environ)


def test_answer_use_case_needs_the_query_password() -> None:
    environ = {
        "DATABASE_URL": "postgresql+psycopg://x@127.0.0.1:5432/easyoptics",
        EMBEDDING_MODEL_VAR: "bge-m3:567m",
    }
    with pytest.raises(SystemExit, match=QUERY_DB_ENV_VAR):
        build_answer_use_case(environ)


def test_answer_use_case_is_wired_without_connecting() -> None:
    environ = {
        "DATABASE_URL": "postgresql+psycopg://x@127.0.0.1:5432/easyoptics",
        QUERY_DB_ENV_VAR: "pw",
        EMBEDDING_MODEL_VAR: "bge-m3:567m",
    }
    assert isinstance(build_answer_use_case(environ), AnswerQuestionUseCase)


@pytest.mark.parametrize("path", ["/docs", "/redoc", "/openapi.json"])
def test_automatic_docs_are_off(client: TestClient, path: str) -> None:
    assert client.get(path).status_code == 404


def test_default_settings_listen_on_localhost() -> None:
    assert load_api_settings({}) == ApiSettings(host="127.0.0.1", port=8000)


def test_environment_changes_only_the_port() -> None:
    settings = load_api_settings({API_PORT_VAR: "8123", "HOST": "0.0.0.0"})
    assert settings == ApiSettings(host="127.0.0.1", port=8123)


@pytest.mark.parametrize("value", ["abc", "0", "65536", "-1", "80.5"])
def test_invalid_port_fails_clearly(value: str) -> None:
    with pytest.raises(SystemExit, match=API_PORT_VAR):
        load_api_settings({API_PORT_VAR: value})


@pytest.fixture
def running_server() -> Iterator[uvicorn.Server]:
    """The API served with the settings of bootstrap.py, on a free port."""
    settings = load_api_settings({})
    # Port 0 asks the OS for a free port; the host stays the one from bootstrap.
    config = api_server_config(ApiSettings(host=settings.host, port=0), use_case())
    config.log_level = "warning"
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    deadline = time.monotonic() + 10
    while not server.started:
        if not thread.is_alive() or time.monotonic() > deadline:
            pytest.fail("The API server did not start.")
        time.sleep(0.05)
    try:
        yield server
    finally:
        server.should_exit = True
        thread.join(timeout=10)


def test_api_listens_only_on_localhost(running_server: uvicorn.Server) -> None:
    """T-01: by default the API is not reachable from outside the machine."""
    addresses = [
        sock.getsockname()
        for listener in running_server.servers
        for sock in listener.sockets
    ]
    assert addresses
    assert {address[0] for address in addresses} == {"127.0.0.1"}

    port = addresses[0][1]
    response = httpx2.get(f"http://127.0.0.1:{port}/health")
    assert response.json() == {"status": "ok"}
