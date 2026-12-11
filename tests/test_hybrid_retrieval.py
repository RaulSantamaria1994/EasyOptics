"""Unit tests for reciprocal rank fusion and hybrid retrieval (#176)."""

import io
import math
from collections.abc import Sequence
from pathlib import Path

import pytest

from easyoptics.application.evaluation import RunEvaluationCliUseCase
from easyoptics.application.hybrid_retrieval import (
    RRF_K,
    HybridRetriever,
    RetrievalMode,
    RetrievalSettings,
    reciprocal_rank_fusion,
)
from easyoptics.bootstrap import build_evaluation_retriever
from easyoptics.domain.embeddings import EmbeddingModelInfo
from easyoptics.domain.evaluation import RetrievedChunk
from easyoptics.infrastructure.lexical_retriever import PostgresLexicalRetriever
from easyoptics.infrastructure.vector_retriever import PostgresVectorRetriever
from easyoptics.presentation.eval_cli import execute_eval_cli


def chunk(chunk_id: int | None, score: float = 0.5) -> RetrievedChunk:
    return RetrievedChunk(
        source_id=f"src-{chunk_id}",
        section_path=("1. Section",),
        page_start=1,
        page_end=1,
        score=score,
        chunk_id=chunk_id,
    )


def ids(chunks: Sequence[RetrievedChunk]) -> list[int | None]:
    return [item.chunk_id for item in chunks]


class FakeRetriever:
    def __init__(self, ranking: Sequence[RetrievedChunk]) -> None:
        self.ranking = tuple(ranking)
        self.calls: list[tuple[str, int]] = []

    def retrieve(self, query: str, *, top_k: int) -> tuple[RetrievedChunk, ...]:
        self.calls.append((query, top_k))
        return self.ranking[:top_k]


def test_rrf_matches_hand_computed_scores() -> None:
    fused = reciprocal_rank_fusion(
        [[chunk(1), chunk(2), chunk(3)], [chunk(3), chunk(1)]], top_k=10
    )
    assert ids(fused) == [1, 3, 2]
    expected = {1: 1 / 61 + 1 / 62, 3: 1 / 63 + 1 / 61, 2: 1 / 62}
    for item in fused:
        assert item.chunk_id is not None
        assert math.isclose(item.score or 0.0, expected[item.chunk_id])
    assert RRF_K == 60


def test_rrf_weights_change_the_order() -> None:
    rankings = [[chunk(1), chunk(2)], [chunk(2), chunk(3)]]
    assert ids(reciprocal_rank_fusion(rankings, top_k=3)) == [2, 1, 3]
    zero = reciprocal_rank_fusion(rankings, weights=(1.0, 0.0), top_k=3)
    assert ids(zero) == [1, 2, 3]
    assert zero[2].score == 0.0


def test_rrf_ties_break_by_lower_chunk_id_and_top_k_cuts() -> None:
    fused = reciprocal_rank_fusion([[chunk(9)], [chunk(4)]], top_k=1)
    assert ids(fused) == [4]


def test_rrf_counts_repeated_chunk_once_and_keeps_first_metadata() -> None:
    first = chunk(5, score=0.9)
    fused = reciprocal_rank_fusion([[first, chunk(5, score=0.1)]], top_k=5)
    assert ids(fused) == [5]
    assert math.isclose(fused[0].score or 0.0, 1 / 61)
    assert fused[0].source_id == first.source_id


def test_rrf_handles_empty_rankings() -> None:
    assert reciprocal_rank_fusion([[], []], top_k=5) == ()
    assert ids(reciprocal_rank_fusion([[], [chunk(2)]], top_k=5)) == [2]


@pytest.mark.parametrize(
    ("kwargs", "message"),
    [
        ({"top_k": 0}, "top_k"),
        ({"top_k": 5, "k": -1}, "k must"),
        ({"top_k": 5, "weights": (1.0,)}, "one entry"),
        ({"top_k": 5, "weights": (1.0, -0.5)}, "non-negative"),
        ({"top_k": 5, "weights": (1.0, math.nan)}, "finite"),
    ],
)
def test_rrf_validates_parameters(kwargs: dict[str, object], message: str) -> None:
    with pytest.raises(ValueError, match=message):
        reciprocal_rank_fusion([[chunk(1)], [chunk(2)]], **kwargs)  # type: ignore[arg-type]


def test_rrf_requires_chunk_ids() -> None:
    with pytest.raises(ValueError, match="chunk_id"):
        reciprocal_rank_fusion([[chunk(None)]], top_k=5)


def test_hybrid_retriever_asks_candidates_from_both_and_fuses() -> None:
    vector = FakeRetriever([chunk(1), chunk(2), chunk(3)])
    lexical = FakeRetriever([chunk(3), chunk(4)])
    hybrid = HybridRetriever(vector, lexical, candidates=50, lexical_weight=1.0)
    fused = hybrid.retrieve("dry eye", top_k=2)
    assert vector.calls == [("dry eye", 50)] and lexical.calls == [("dry eye", 50)]
    assert ids(fused) == [3, 1]


def test_hybrid_retriever_asks_at_least_top_k_candidates() -> None:
    vector = FakeRetriever([chunk(1)])
    lexical = FakeRetriever([])
    HybridRetriever(vector, lexical, candidates=3).retrieve("q", top_k=10)
    assert vector.calls == [("q", 10)]


@pytest.mark.parametrize(
    "kwargs",
    [{"candidates": 0}, {"lexical_weight": -1.0}, {"k": -1}],
)
def test_hybrid_retriever_validates_parameters(kwargs: dict[str, object]) -> None:
    with pytest.raises(ValueError):
        HybridRetriever(FakeRetriever([]), FakeRetriever([]), **kwargs)  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="top_k"):
        HybridRetriever(FakeRetriever([]), FakeRetriever([])).retrieve("q", top_k=0)


class FakeEmbedder:
    @property
    def model_info(self) -> EmbeddingModelInfo:
        return EmbeddingModelInfo(
            provider="ollama", name="fake", version="v1", dimensions=3
        )

    def embed(self, texts: Sequence[str]) -> list[tuple[float, ...]]:
        return [(1.0, 0.0, 0.0) for _ in texts]


def test_build_evaluation_retriever_selects_each_variant() -> None:
    engine = object()
    model = FakeEmbedder()

    def factory() -> object:
        return engine

    def build(settings: RetrievalSettings, with_model: bool = True) -> object:
        return build_evaluation_retriever(
            settings,
            embedding_model=model if with_model else None,
            engine_factory=factory,  # type: ignore[arg-type]
        )

    assert build(RetrievalSettings(), with_model=False) is None
    assert isinstance(build(RetrievalSettings()), PostgresVectorRetriever)
    assert isinstance(
        build(RetrievalSettings(mode=RetrievalMode.LEXICAL), with_model=False),
        PostgresLexicalRetriever,
    )
    assert isinstance(
        build(RetrievalSettings(mode=RetrievalMode.HYBRID)), HybridRetriever
    )


@pytest.mark.parametrize(
    ("settings", "with_model", "message"),
    [
        (RetrievalSettings(mode=RetrievalMode.HYBRID), False, "embedding model"),
        (RetrievalSettings(candidates=20), True, "--candidates"),
        (
            RetrievalSettings(mode=RetrievalMode.LEXICAL, lexical_weight=0.5),
            False,
            "--lexical-weight",
        ),
        (RetrievalSettings(lexical_ts_config="english"), True, "--lexical-ts-config"),
    ],
)
def test_build_evaluation_retriever_rejects_options_of_other_variants(
    settings: RetrievalSettings, with_model: bool, message: str
) -> None:
    with pytest.raises(ValueError, match=message):
        build_evaluation_retriever(
            settings,
            embedding_model=FakeEmbedder() if with_model else None,
            engine_factory=lambda: pytest.fail("engine must not be created"),
        )


def test_eval_cli_passes_retrieval_settings_and_reports_errors() -> None:
    received: list[RetrievalSettings] = []

    def factory(
        manifest: Path, settings: RetrievalSettings, *, answers: bool = False
    ) -> RunEvaluationCliUseCase:
        received.append(settings)
        raise ValueError("--retrieval hybrid needs an embedding model")

    err = io.StringIO()
    code = execute_eval_cli(
        [
            "run",
            "--retrieval",
            "hybrid",
            "--candidates",
            "20",
            "--lexical-weight",
            "0.5",
            "--lexical-ts-config",
            "english",
        ],
        run_with_retrieval_factory=factory,
        stdout=io.StringIO(),
        stderr=err,
    )
    assert code == 2
    assert "needs an embedding model" in err.getvalue()
    assert received == [
        RetrievalSettings(
            mode=RetrievalMode.HYBRID,
            candidates=20,
            lexical_weight=0.5,
            lexical_ts_config="english",
        )
    ]


def test_eval_cli_defaults_to_vector_retrieval() -> None:
    received: list[RetrievalSettings] = []

    def factory(
        manifest: Path, settings: RetrievalSettings, *, answers: bool = False
    ) -> RunEvaluationCliUseCase:
        received.append(settings)
        raise ValueError("stop")

    execute_eval_cli(
        ["run"],
        run_with_retrieval_factory=factory,
        stdout=io.StringIO(),
        stderr=io.StringIO(),
    )
    assert received == [RetrievalSettings()]
