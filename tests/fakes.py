"""Deterministic fake adapters for unit and integration tests."""

import hashlib
import math
from collections.abc import Sequence

from easyoptics.domain.embeddings import EmbeddingModelInfo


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
