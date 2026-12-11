"""Unit tests for the keep-alive local Ollama HTTP client (#192)."""

import http.client
import json
from collections.abc import Sequence

import pytest

from easyoptics.infrastructure.ollama_embeddings import (
    LOCAL_OLLAMA_HOST,
    LocalOllamaHttpClient,
    OllamaEmbeddingModel,
    OllamaError,
)
from easyoptics.infrastructure.ollama_reranker import OllamaReranker


class FakeResponse:
    def __init__(self, status: int, body: bytes) -> None:
        self.status = status
        self._body = body

    def read(self) -> bytes:
        return self._body


class FakeConnection:
    """Plays a script: each item is a response or an exception to raise."""

    def __init__(self, script: list[object]) -> None:
        self.script = script
        self.requests: list[tuple[str, str]] = []
        self.closed = False

    def request(self, method: str, path: str, body: object, headers: object) -> None:
        self.requests.append((method, path))
        item = self.script[0]
        if isinstance(item, BaseException):
            self.script.pop(0)
            raise item

    def getresponse(self) -> FakeResponse:
        item = self.script.pop(0)
        if isinstance(item, BaseException):
            raise item
        assert isinstance(item, FakeResponse)
        return item

    def close(self) -> None:
        self.closed = True


def ok(payload: object) -> FakeResponse:
    return FakeResponse(200, json.dumps(payload).encode("utf-8"))


class Factory:
    def __init__(self, scripts: Sequence[list[object]]) -> None:
        self.scripts = list(scripts)
        self.opened: list[FakeConnection] = []
        self.hosts: list[str] = []

    def __call__(self, host: str, port: int, timeout: float) -> FakeConnection:
        self.hosts.append(host)
        conn = FakeConnection(self.scripts.pop(0))
        self.opened.append(conn)
        return conn


def client(factory: Factory) -> LocalOllamaHttpClient:
    return LocalOllamaHttpClient(11434, 5.0, connection_factory=factory)  # type: ignore[arg-type]


def test_consecutive_requests_reuse_one_connection() -> None:
    factory = Factory([[ok({"a": 1}), ok({"b": 2}), ok({"c": 3})]])
    http_client = client(factory)
    assert http_client.request("GET", "/api/tags", None) == {"a": 1}
    assert http_client.request("POST", "/api/embed", {"x": 1}) == {"b": 2}
    assert http_client.request("POST", "/api/generate", {"y": 2}) == {"c": 3}
    assert len(factory.opened) == 1
    assert factory.hosts == [LOCAL_OLLAMA_HOST]


@pytest.mark.parametrize(
    "error",
    [
        http.client.RemoteDisconnected("closed"),
        ConnectionResetError("reset"),
        BrokenPipeError("pipe"),
        http.client.CannotSendRequest("idle"),
    ],
)
def test_closed_connection_is_reopened_and_request_retried_once(
    error: BaseException,
) -> None:
    factory = Factory([[ok({"a": 1}), error], [ok({"b": 2})]])
    http_client = client(factory)
    http_client.request("GET", "/api/tags", None)
    assert http_client.request("POST", "/api/generate", {"q": 1}) == {"b": 2}
    assert len(factory.opened) == 2
    assert factory.opened[0].closed
    assert factory.opened[1].requests == [("POST", "/api/generate")]


def test_second_consecutive_failure_raises_ollama_error() -> None:
    factory = Factory(
        [[http.client.RemoteDisconnected("x")], [ConnectionResetError("y")]]
    )
    with pytest.raises(OllamaError, match="Failed to connect"):
        client(factory).request("GET", "/api/tags", None)
    assert len(factory.opened) == 2


def test_connection_refused_is_not_retried() -> None:
    factory = Factory([[ConnectionRefusedError("refused")]])
    with pytest.raises(OllamaError, match="Failed to connect"):
        client(factory).request("GET", "/api/tags", None)
    assert len(factory.opened) == 1


def test_http_errors_and_invalid_json_are_not_retried() -> None:
    factory = Factory([[FakeResponse(500, b"boom"), FakeResponse(200, b"[1]")]])
    http_client = client(factory)
    with pytest.raises(OllamaError, match="HTTP 500"):
        http_client.request("GET", "/api/tags", None)
    with pytest.raises(OllamaError, match="Expected JSON object"):
        http_client.request("GET", "/api/tags", None)
    assert len(factory.opened) == 1


def test_close_drops_the_connection() -> None:
    factory = Factory([[ok({})], [ok({})]])
    http_client = client(factory)
    http_client.request("GET", "/api/tags", None)
    http_client.close()
    http_client.request("GET", "/api/tags", None)
    assert len(factory.opened) == 2 and factory.opened[0].closed


def test_adapters_use_a_persistent_client_by_default() -> None:
    for adapter in (OllamaEmbeddingModel(model_name="m"), OllamaReranker()):
        bound = adapter._request_fn
        assert isinstance(getattr(bound, "__self__", None), LocalOllamaHttpClient)
