import math

import pytest
from fakes import FakeEmbeddingModel

from easyoptics.domain.embeddings import (
    EmbeddingModel,
    EmbeddingModelInfo,
    EmbeddingModelStatus,
)


def encode_with_port(
    model: EmbeddingModel, texts: list[str]
) -> list[tuple[float, ...]]:
    return model.embed(texts)


def test_fake_embedding_model_implements_port_deterministically() -> None:
    model = FakeEmbeddingModel(dimensions=6)

    first = encode_with_port(model, ["dry eye guideline", "myopia control"])
    second = encode_with_port(model, ["dry eye guideline", "myopia control"])

    assert model.model_info == EmbeddingModelInfo(
        provider="fake",
        name="deterministic-hash",
        version="1",
        dimensions=6,
    )
    assert first == second
    assert len(first) == 2
    assert all(len(vec) == 6 for vec in first)
    assert first[0] != first[1]
    assert math.isclose(sum(x * x for x in first[0]), 1.0, rel_tol=1e-6)
    assert model.calls == [
        ("dry eye guideline", "myopia control"),
        ("dry eye guideline", "myopia control"),
    ]


def test_fake_embedding_model_handles_empty_input() -> None:
    model = FakeEmbeddingModel()
    assert model.embed([]) == []


@pytest.mark.parametrize(
    ("provider", "name", "version", "dimensions"),
    [
        ("", "model", "1", 4),
        ("fake", "   ", "1", 4),
        ("fake", "model", "", 4),
        ("fake", "model", "1", 0),
        ("fake", "model", "1", -3),
    ],
)
def test_embedding_model_info_rejects_invalid_values(
    provider: str, name: str, version: str, dimensions: int
) -> None:
    with pytest.raises(ValueError):
        EmbeddingModelInfo(
            provider=provider,
            name=name,
            version=version,
            dimensions=dimensions,
        )


def test_embedding_model_status_values() -> None:
    assert {status.value for status in EmbeddingModelStatus} == {
        "building",
        "active",
        "retired",
    }
