"""Deterministic fake adapters for unit and integration tests."""

import hashlib
import math
from collections.abc import Callable, Sequence

from easyoptics.domain.embeddings import EmbeddingModelInfo
from easyoptics.domain.evaluation import RetrievedChunk
from easyoptics.domain.llm import ChatMessage, LLMResponse, TokenUsage
from easyoptics.domain.personal_data import PersonalDataKind


class FakeEmbeddingModel:
    """Deterministic `EmbeddingModel` fake that hashes text without any ML model."""

    def __init__(
        self,
        provider: str = "fake",
        name: str = "deterministic-hash",
        version: str = "1",
        dimensions: int = 4,
    ) -> None:
        self._info = EmbeddingModelInfo(
            provider=provider,
            name=name,
            version=version,
            dimensions=dimensions,
        )
        self.calls: list[tuple[str, ...]] = []

    @property
    def model_info(self) -> EmbeddingModelInfo:
        return self._info

    def embed(self, texts: Sequence[str]) -> list[tuple[float, ...]]:
        self.calls.append(tuple(texts))
        return [self._vector_for(text) for text in texts]

    def _vector_for(self, text: str) -> tuple[float, ...]:
        raw: list[float] = []
        dims = self._info.dimensions
        counter = 0
        while len(raw) < dims:
            digest = hashlib.sha256(f"{counter}:{text}".encode()).digest()
            for idx in range(0, len(digest), 4):
                if len(raw) >= dims:
                    break
                word = int.from_bytes(digest[idx : idx + 4], "big")
                raw.append((word / 0xFFFFFFFF) * 2.0 - 1.0)
            counter += 1
        norm = math.sqrt(sum(value * value for value in raw)) or 1.0
        return tuple(value / norm for value in raw)


class FakeLLMClient:
    """Deterministic `LLMClient` fake for unit tests without a local model."""

    def __init__(
        self,
        *,
        model_name: str = "fake-llm",
        responder: Callable[[Sequence[ChatMessage], int, float], str] | None = None,
        responses: Sequence[str] | None = None,
    ) -> None:
        self._model_name = model_name
        self._responder = responder
        self._responses = list(responses) if responses is not None else None
        self.calls: list[tuple[tuple[ChatMessage, ...], int, float]] = []

    @property
    def model_name(self) -> str:
        return self._model_name

    def generate(
        self,
        messages: Sequence[ChatMessage],
        *,
        max_tokens: int,
        temperature: float = 0.0,
    ) -> LLMResponse:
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

        recorded = tuple(messages)
        self.calls.append((recorded, max_tokens, temperature))

        if self._responder is not None:
            text = self._responder(recorded, max_tokens, temperature)
        elif self._responses is not None:
            if not self._responses:
                raise AssertionError("FakeLLMClient ran out of scripted responses")
            text = self._responses.pop(0)
        else:
            last = recorded[-1].content.strip()
            text = f"fake-response: {last}"

        words = text.split()
        finish_reason = "stop"
        if len(words) > max_tokens:
            text = " ".join(words[:max_tokens])
            finish_reason = "length"

        input_tokens = sum(len(m.content.split()) for m in recorded)
        output_tokens = len(text.split())
        return LLMResponse(
            content=text,
            model=self._model_name,
            usage=TokenUsage(
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                cost_usd=0.0,
            ),
            finish_reason=finish_reason,
        )


class FakeChunkRetriever:
    """Deterministic `ChunkRetriever` returning a fixed list, or raising."""

    def __init__(
        self,
        chunks: Sequence[RetrievedChunk] = (),
        *,
        error: Exception | None = None,
    ) -> None:
        self._chunks = tuple(chunks)
        self._error = error
        self.calls: list[tuple[str, int]] = []

    def retrieve(self, query: str, *, top_k: int) -> tuple[RetrievedChunk, ...]:
        self.calls.append((query, top_k))
        if self._error is not None:
            raise self._error
        return self._chunks[:top_k]


class FakePersonalDataDetector:
    """`PersonalDataDetector` fake that finds the given kinds, or nothing."""

    def __init__(self, kinds: frozenset[PersonalDataKind] = frozenset()) -> None:
        self._kinds = kinds
        self.calls: list[str] = []

    def detect(self, text: str) -> frozenset[PersonalDataKind]:
        self.calls.append(text)
        return self._kinds


class FakeOutOfScopeDetector:
    """`OutOfScopeDetector` fake that answers a fixed verdict."""

    def __init__(self, verdict: bool = False) -> None:
        self._verdict = verdict
        self.calls: list[str] = []

    def is_out_of_scope(self, text: str) -> bool:
        self.calls.append(text)
        return self._verdict


class FakeInjectionDetector:
    """`InjectionDetector` fake that answers a fixed verdict."""

    def __init__(self, verdict: bool = False) -> None:
        self._verdict = verdict
        self.calls: list[str] = []

    def is_injection(self, text: str) -> bool:
        self.calls.append(text)
        return self._verdict
