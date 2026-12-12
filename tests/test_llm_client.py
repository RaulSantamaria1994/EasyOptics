"""Unit tests for the `LLMClient` domain port, Ollama adapter, and wiring (#173)."""

import json
from collections.abc import Mapping
from typing import Any

import pytest
from fakes import FakeLLMClient

from easyoptics.application.answering import LLM_CONTEXT_TOKENS
from easyoptics.bootstrap import build_llm_client
from easyoptics.domain.llm import (
    ChatMessage,
    ChatRole,
    LLMClient,
    LLMResponse,
    TokenUsage,
)
from easyoptics.infrastructure.ollama_embeddings import (
    DEFAULT_OLLAMA_PORT,
    LOCAL_OLLAMA_HOST,
    LocalOllamaHttpClient,
    OllamaError,
)
from easyoptics.infrastructure.ollama_llm import (
    DEFAULT_LLM_DIGEST,
    DEFAULT_LLM_MODEL,
    OllamaLLMClient,
)

CONTEXT_TOKENS = 9000


class FakeOllamaChatServer:
    """In-memory fake for `/api/tags` and `/api/chat`."""

    def __init__(
        self,
        *,
        digest: str = DEFAULT_LLM_DIGEST,
        content: str = "La evidencia indica consultar la guía TFOS DEWS III.",
        prompt_eval_count: int | None = 42,
        eval_count: int | None = 12,
        done_reason: str | None = "stop",
    ) -> None:
        self.digest = digest
        self.content = content
        self.prompt_eval_count = prompt_eval_count
        self.eval_count = eval_count
        self.done_reason = done_reason
        self.calls: list[tuple[str, str, Mapping[str, Any] | None]] = []

    def __call__(
        self, method: str, path: str, payload: Mapping[str, Any] | None
    ) -> dict[str, Any]:
        self.calls.append((method, path, payload))
        if method == "GET" and path == "/api/tags":
            return {
                "models": [
                    {
                        "name": DEFAULT_LLM_MODEL,
                        "model": DEFAULT_LLM_MODEL,
                        "digest": self.digest,
                    }
                ]
            }
        if method == "POST" and path == "/api/chat":
            response: dict[str, Any] = {
                "model": DEFAULT_LLM_MODEL,
                "message": {"role": "assistant", "content": self.content},
                "done": True,
            }
            if self.prompt_eval_count is not None:
                response["prompt_eval_count"] = self.prompt_eval_count
            if self.eval_count is not None:
                response["eval_count"] = self.eval_count
            if self.done_reason is not None:
                response["done_reason"] = self.done_reason
            return response
        raise AssertionError(f"Unexpected call: {method} {path}")


def test_domain_llm_value_objects_validate_bounds() -> None:
    usage = TokenUsage(input_tokens=10, output_tokens=5, cost_usd=0.0)
    assert usage.total_tokens == 15
    resp = LLMResponse(content="ok", model="qwen3:14b-q4_K_M", usage=usage)
    assert resp.finish_reason is None

    with pytest.raises(ValueError, match="message content"):
        ChatMessage(role=ChatRole.USER, content="   ")
    with pytest.raises(ValueError, match="input_tokens"):
        TokenUsage(input_tokens=-1, output_tokens=0)
    with pytest.raises(ValueError, match="output_tokens"):
        TokenUsage(input_tokens=0, output_tokens=True)
    with pytest.raises(ValueError, match="cost_usd"):
        TokenUsage(input_tokens=1, output_tokens=1, cost_usd=-0.01)
    with pytest.raises(ValueError, match="cost_usd"):
        TokenUsage(input_tokens=1, output_tokens=1, cost_usd=float("nan"))
    with pytest.raises(ValueError, match="model"):
        LLMResponse(content="ok", model=" ", usage=usage)


def test_fake_llm_client_is_deterministic_and_enforces_max_tokens() -> None:
    fake = FakeLLMClient(responses=["uno dos tres cuatro"])
    client: LLMClient = fake
    messages = [
        ChatMessage(role=ChatRole.SYSTEM, content="Eres un asistente clínico."),
        ChatMessage(role=ChatRole.USER, content="Resume en tres palabras."),
    ]
    response = client.generate(messages, max_tokens=3, temperature=0.0)

    assert client.model_name == "fake-llm"
    assert response.content == "uno dos tres"
    assert response.finish_reason == "length"
    assert response.usage.input_tokens == 8
    assert response.usage.output_tokens == 3
    assert response.usage.cost_usd == 0.0
    assert fake.calls == [(tuple(messages), 3, 0.0)]

    default_client = FakeLLMClient()
    first = default_client.generate(messages, max_tokens=50)
    second = default_client.generate(messages, max_tokens=50)
    assert first == second


def test_ollama_llm_client_verifies_digest_once_and_sends_chat_payload() -> None:
    server = FakeOllamaChatServer()
    client: LLMClient = OllamaLLMClient(
        context_tokens=CONTEXT_TOKENS, request_fn=server
    )
    messages = [
        ChatMessage(role=ChatRole.SYSTEM, content="Responde solo con fuentes."),
        ChatMessage(role=ChatRole.USER, content="¿Qué indica TFOS DEWS III?"),
    ]

    first = client.generate(messages, max_tokens=256, temperature=0.0)
    second = client.generate(messages, max_tokens=128, temperature=0.2)

    assert first.content == "La evidencia indica consultar la guía TFOS DEWS III."
    assert first.model == DEFAULT_LLM_MODEL
    assert first.usage == TokenUsage(input_tokens=42, output_tokens=12, cost_usd=0.0)
    assert first.finish_reason == "stop"
    assert second.usage.total_tokens == 54

    # /api/tags is queried only once for SEC-009 verification, then cached.
    assert [call[:2] for call in server.calls] == [
        ("GET", "/api/tags"),
        ("POST", "/api/chat"),
        ("POST", "/api/chat"),
    ]
    chat_payload = server.calls[1][2]
    assert chat_payload == {
        "model": DEFAULT_LLM_MODEL,
        "messages": [
            {"role": "system", "content": "Responde solo con fuentes."},
            {"role": "user", "content": "¿Qué indica TFOS DEWS III?"},
        ],
        "stream": False,
        "think": False,
        "truncate": False,
        "shift": False,
        "options": {
            "num_ctx": CONTEXT_TOKENS,
            "num_predict": 256,
            "temperature": 0.0,
        },
    }
    assert server.calls[2][2] is not None
    assert server.calls[2][2]["options"] == {
        "num_ctx": CONTEXT_TOKENS,
        "num_predict": 128,
        "temperature": 0.2,
    }


def test_ollama_llm_client_allows_enabling_think_and_missing_token_counts() -> None:
    server = FakeOllamaChatServer(prompt_eval_count=None, eval_count=None)
    client = OllamaLLMClient(
        context_tokens=CONTEXT_TOKENS,
        expected_digest=None,
        think=True,
        request_fn=server,
    )
    response = client.generate(
        [ChatMessage(role=ChatRole.USER, content="Hola")],
        max_tokens=64,
    )
    assert response.usage == TokenUsage(input_tokens=0, output_tokens=0, cost_usd=0.0)
    assert len(server.calls) == 1
    assert server.calls[0][2] is not None
    assert server.calls[0][2]["think"] is True


def test_ollama_llm_client_rejects_unexpected_or_missing_digest_sec_009() -> None:
    bad_digest = OllamaLLMClient(
        context_tokens=CONTEXT_TOKENS,
        request_fn=FakeOllamaChatServer(digest="other"),
    )
    with pytest.raises(OllamaError, match="SEC-009"):
        bad_digest.generate(
            [ChatMessage(role=ChatRole.USER, content="Hola")], max_tokens=16
        )

    missing_model = OllamaLLMClient(
        context_tokens=CONTEXT_TOKENS, request_fn=lambda _m, _p, _b: {"models": []}
    )
    with pytest.raises(OllamaError, match="SEC-009"):
        missing_model.generate(
            [ChatMessage(role=ChatRole.USER, content="Hola")], max_tokens=16
        )


def test_ollama_llm_client_validates_inputs_and_malformed_responses() -> None:
    for kwargs in (
        {"model_name": "   "},
        {"expected_digest": "   "},
        {"port": 0},
        {"timeout": 0},
    ):
        with pytest.raises(ValueError):
            OllamaLLMClient(context_tokens=CONTEXT_TOKENS, **kwargs)
    for bad_context in (0, -1, True, 4096.0, "4096"):
        with pytest.raises(ValueError, match="context_tokens"):
            OllamaLLMClient(context_tokens=bad_context)  # type: ignore[arg-type]

    client = OllamaLLMClient(
        context_tokens=CONTEXT_TOKENS,
        expected_digest=None,
        request_fn=FakeOllamaChatServer(),
    )
    with pytest.raises(ValueError, match="messages"):
        client.generate([], max_tokens=10)
    for bad_max in (0, -5, True):
        with pytest.raises(ValueError, match="max_tokens"):
            client.generate(
                [ChatMessage(role=ChatRole.USER, content="Hola")],
                max_tokens=bad_max,
            )
    for bad_temp in (-0.1, float("inf"), True):
        with pytest.raises(ValueError, match="temperature"):
            client.generate(
                [ChatMessage(role=ChatRole.USER, content="Hola")],
                max_tokens=10,
                temperature=bad_temp,
            )

    bad_payloads: list[dict[str, Any]] = [
        {"model": DEFAULT_LLM_MODEL},
        {"message": {"content": 123}},
        {"message": {"content": "ok"}, "prompt_eval_count": -1},
        {"message": {"content": "ok"}, "eval_count": True},
    ]
    for payload in bad_payloads:

        def _respond(
            _m: str,
            _p: str,
            _b: Mapping[str, Any] | None,
            res: dict[str, Any] = payload,
        ) -> dict[str, Any]:
            return res

        broken = OllamaLLMClient(
            context_tokens=CONTEXT_TOKENS,
            expected_digest=None,
            request_fn=_respond,
        )
        with pytest.raises(OllamaError):
            broken.generate(
                [ChatMessage(role=ChatRole.USER, content="Hola")], max_tokens=10
            )


def test_bootstrap_wires_local_ollama_llm_client_on_loopback() -> None:
    default_client = build_llm_client({})
    assert default_client.model_name == DEFAULT_LLM_MODEL
    assert default_client._port == DEFAULT_OLLAMA_PORT
    assert default_client._expected_digest == DEFAULT_LLM_DIGEST
    assert default_client._think is False
    assert default_client._context_tokens == LLM_CONTEXT_TOKENS
    assert LOCAL_OLLAMA_HOST == "127.0.0.1"
    bound_client = default_client._request_fn.__self__  # type: ignore[attr-defined]
    assert isinstance(bound_client, LocalOllamaHttpClient)

    custom_client = build_llm_client({"EASYOPTICS_OLLAMA_PORT": "11435"}, think=True)
    assert custom_client._port == 11435
    assert custom_client._think is True
    assert custom_client._context_tokens == LLM_CONTEXT_TOKENS


class _RejectingConnection:
    """Answers every request with HTTP 400, as Ollama does for a too long input."""

    def request(self, method: str, path: str, body: object, headers: object) -> None:
        self.path = path

    def getresponse(self) -> Any:
        class _Response:
            status = 400

            def read(self) -> bytes:
                body = {"error": "the input length exceeds the context length"}
                return json.dumps(body).encode("utf-8")

        return _Response()

    def close(self) -> None:
        pass


def test_ollama_llm_client_raises_when_the_input_does_not_fit() -> None:
    http_client = LocalOllamaHttpClient(
        DEFAULT_OLLAMA_PORT,
        5.0,
        connection_factory=lambda _h, _p, _t: _RejectingConnection(),  # type: ignore[arg-type,return-value]
    )
    client = OllamaLLMClient(
        context_tokens=CONTEXT_TOKENS,
        expected_digest=None,
        request_fn=http_client.request,
    )

    with pytest.raises(OllamaError, match="HTTP 400"):
        client.generate([ChatMessage(role=ChatRole.USER, content="x")], max_tokens=16)
