"""Local Ollama adapter for the `LLMClient` port (#173, ADR 0006, ADR 0012)."""

import math
from collections.abc import Callable, Mapping, Sequence
from typing import Any

from easyoptics.domain.llm import ChatMessage, LLMResponse, TokenUsage
from easyoptics.infrastructure.ollama_embeddings import (
    DEFAULT_OLLAMA_PORT,
    DEFAULT_OLLAMA_TIMEOUT_SECONDS,
    LocalOllamaHttpClient,
    OllamaError,
    validate_ollama_port,
    verify_ollama_model_digest,
)

# Model fixed in ADR 0012 (`qwen3:14b-q4_K_M`, OCI manifest digest).
DEFAULT_LLM_MODEL = "qwen3:14b-q4_K_M"
DEFAULT_LLM_DIGEST = "bdbd181c33f2ed1b31c972991882db3cf4d192569092138a7d29e973cd9debe8"


def _read_token_count(payload: Mapping[str, Any], key: str) -> int:
    value = payload.get(key)
    if value is None:
        return 0
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise OllamaError(f"Ollama /api/chat returned invalid {key}: {value!r}")
    return value


class OllamaLLMClient:
    """`LLMClient` calling local Ollama `/api/chat` on loopback (SEC-013)."""

    def __init__(
        self,
        *,
        context_tokens: int,
        model_name: str = DEFAULT_LLM_MODEL,
        expected_digest: str | None = DEFAULT_LLM_DIGEST,
        port: int = DEFAULT_OLLAMA_PORT,
        timeout: float = DEFAULT_OLLAMA_TIMEOUT_SECONDS,
        think: bool = False,
        request_fn: (
            Callable[[str, str, Mapping[str, Any] | None], dict[str, Any]] | None
        ) = None,
    ) -> None:
        """Initialize the local Ollama chat client; digest is checked on first use."""
        cleaned_name = model_name.strip()
        if not cleaned_name:
            raise ValueError("model_name must not be empty")
        cleaned_digest: str | None = None
        if expected_digest is not None:
            cleaned_digest = expected_digest.strip()
            if not cleaned_digest:
                raise ValueError("expected_digest must not be blank when provided")
        if (
            isinstance(context_tokens, bool)
            or not isinstance(context_tokens, int)
            or context_tokens <= 0
        ):
            raise ValueError("context_tokens must be a positive integer")
        validate_ollama_port(port)
        if timeout <= 0:
            raise ValueError("timeout must be positive")
        self._model_name = cleaned_name
        self._expected_digest = cleaned_digest
        self._port = port
        self._timeout = timeout
        self._think = think
        self._context_tokens = context_tokens
        self._request_fn = (
            request_fn or LocalOllamaHttpClient(self._port, self._timeout).request
        )
        self._verified = cleaned_digest is None

    @property
    def model_name(self) -> str:
        """Return the configured Ollama model name."""
        return self._model_name

    def _verify_digest(self) -> None:
        if self._verified or self._expected_digest is None:
            return
        verify_ollama_model_digest(
            self._request_fn,
            self._model_name,
            self._expected_digest,
            role="LLM model",
        )
        self._verified = True

    def generate(
        self,
        messages: Sequence[ChatMessage],
        *,
        max_tokens: int,
        temperature: float = 0.0,
    ) -> LLMResponse:
        """Send `messages` to local Ollama `/api/chat` within `max_tokens`."""
        if not messages:
            raise ValueError("messages must not be empty")
        if isinstance(max_tokens, bool) or max_tokens <= 0:
            raise ValueError("max_tokens must be a positive integer")
        if (
            isinstance(temperature, bool)
            or not math.isfinite(temperature)
            or temperature < 0.0
        ):
            raise ValueError("temperature must be finite and non-negative")

        self._verify_digest()
        payload = {
            "model": self._model_name,
            "messages": [
                {"role": message.role.value, "content": message.content}
                for message in messages
            ],
            "stream": False,
            "think": self._think,
            # Ollama v0.40.22 (`api/types.go`) defaults both to true, which
            # trims the input silently; false makes it return HTTP 400 instead.
            "truncate": False,
            "shift": False,
            "options": {
                "num_ctx": self._context_tokens,
                "num_predict": max_tokens,
                "temperature": temperature,
            },
        }
        response = self._request_fn("POST", "/api/chat", payload)

        raw_message = response.get("message")
        if not isinstance(raw_message, Mapping):
            raise OllamaError("Ollama /api/chat returned no message object")
        content = raw_message.get("content")
        if not isinstance(content, str):
            raise OllamaError("Ollama /api/chat returned non-string message.content")

        input_tokens = _read_token_count(response, "prompt_eval_count")
        output_tokens = _read_token_count(response, "eval_count")

        raw_model = response.get("model")
        model_used = (
            raw_model.strip()
            if isinstance(raw_model, str) and raw_model.strip()
            else self._model_name
        )
        raw_reason = response.get("done_reason")
        finish_reason = (
            raw_reason.strip()
            if isinstance(raw_reason, str) and raw_reason.strip()
            else None
        )

        return LLMResponse(
            content=content,
            model=model_used,
            usage=TokenUsage(
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                cost_usd=0.0,
            ),
            finish_reason=finish_reason,
        )
