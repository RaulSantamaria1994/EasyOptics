"""Unit tests for the configuration of the aggregated evaluation report (#183)."""

import json
from pathlib import Path
from typing import Any

import pytest
from test_evaluation_regression import CONFIG, _baseline, _report_like
from test_evaluation_repetitions import FINGERPRINT, FakeFingerprinter, _runner

from easyoptics.application.evaluation import RunEvaluationCliUseCase
from easyoptics.application.hybrid_retrieval import (
    NO_EMBEDDING_CONFIGURED,
    NO_EMBEDDING_FOR_LEXICAL,
    NO_GENERATION,
    NO_JUDGE,
    NO_PROMPTS,
    NO_RERANK,
    RerankInstruction,
    RetrievalMode,
    RetrievalSettings,
    build_evaluation_configuration,
)
from easyoptics.application.regression import check_regression
from easyoptics.bootstrap import build_run_configuration
from easyoptics.domain.embeddings import EmbeddingModelInfo
from easyoptics.domain.evaluation import (
    EvaluationConfiguration,
    RetrievalConfiguration,
)
from easyoptics.infrastructure.lexical_retriever import DEFAULT_QUESTION_TS_CONFIG
from easyoptics.infrastructure.ollama_reranker import (
    DEFAULT_RERANKER_DIGEST,
    DEFAULT_RERANKER_MODEL,
)

EMBEDDING = EmbeddingModelInfo(
    provider="ollama", name="bge-m3:567m", version="d" * 64, dimensions=1024
)
LATER = {
    "generation_model": NO_GENERATION,
    "judge_model": NO_JUDGE,
    "prompts_version": NO_PROMPTS,
}


def configure(
    settings: RetrievalSettings,
    *,
    embedding_model: EmbeddingModelInfo | None = EMBEDDING,
    reranker_name: str | None = None,
    reranker_version: str | None = None,
) -> dict[str, Any]:
    return build_evaluation_configuration(
        settings,
        embedding_model=embedding_model,
        reranker_name=reranker_name,
        reranker_version=reranker_version,
        default_ts_config="spanish",
    ).to_dict(top_k=5)


def test_vector_run_records_embedding_and_retrieval() -> None:
    assert configure(RetrievalSettings()) == {
        "embedding_model": {
            "provider": "ollama",
            "name": "bge-m3:567m",
            "version": "d" * 64,
            "dimensions": 1024,
        },
        "retrieval": {
            "method": "vector",
            "top_k": 5,
            "use_active_model": False,
            "candidates": None,
            "lexical_weight": None,
            "lexical_ts_config": None,
        },
        "reranker_model": None,
        "generation_model": None,
        "judge_model": None,
        "prompts_version": None,
        "not_applicable_reason": dict(
            sorted({**LATER, "reranker_model": NO_RERANK}.items())
        ),
    }


def test_hybrid_run_records_fusion_parameters() -> None:
    data = configure(
        RetrievalSettings(mode=RetrievalMode.HYBRID, candidates=20, lexical_weight=0.5)
    )
    assert data["retrieval"] == {
        "method": "hybrid",
        "top_k": 5,
        "use_active_model": False,
        "candidates": 20,
        "lexical_weight": 0.5,
        "lexical_ts_config": "spanish",
    }


def test_lexical_run_leaves_out_the_embedding_model() -> None:
    data = configure(
        RetrievalSettings(mode=RetrievalMode.LEXICAL, lexical_ts_config="english")
    )
    assert data["embedding_model"] is None
    assert data["not_applicable_reason"]["embedding_model"] == NO_EMBEDDING_FOR_LEXICAL
    assert data["retrieval"]["lexical_ts_config"] == "english"
    assert data["retrieval"]["candidates"] is None


def test_run_without_embedding_model_says_why() -> None:
    data = configure(RetrievalSettings(), embedding_model=None)
    assert data["embedding_model"] is None
    assert data["not_applicable_reason"]["embedding_model"] == NO_EMBEDDING_CONFIGURED


def test_reranked_run_records_the_reranker() -> None:
    data = configure(
        RetrievalSettings(
            rerank=True,
            rerank_candidates=10,
            rerank_instruction=RerankInstruction.OFFICIAL,
        ),
        reranker_name="reranker",
        reranker_version="r" * 64,
    )
    assert data["reranker_model"] == {
        "name": "reranker",
        "version": "r" * 64,
        "candidates": 10,
        "instruction": "official",
    }
    assert "reranker_model" not in data["not_applicable_reason"]


def test_rerank_needs_the_reranker_name() -> None:
    with pytest.raises(ValueError, match="reranker model name"):
        configure(RetrievalSettings(rerank=True))


@pytest.mark.parametrize(
    "reasons",
    [{}, {**LATER, "reranker_model": NO_RERANK, "embedding_model": "x"}],
)
def test_every_missing_field_needs_exactly_one_reason(reasons: dict[str, str]) -> None:
    with pytest.raises(ValueError, match="missing fields"):
        EvaluationConfiguration(
            retrieval=RetrievalConfiguration(method="vector", use_active_model=False),
            embedding_model=EMBEDDING,
            not_applicable_reason=reasons,
        )


def test_aggregated_report_has_configuration_after_top_k() -> None:
    configuration = build_evaluation_configuration(
        RetrievalSettings(), embedding_model=EMBEDDING, default_ts_config="spanish"
    )
    facade = RunEvaluationCliUseCase(
        _runner(0.01),
        fingerprinter=FakeFingerprinter(FINGERPRINT, FINGERPRINT),
        configuration=configuration,
    )

    data = json.loads(facade.execute(Path("x"), top_k=3, repetitions=2).report_json)

    keys = list(data)
    assert keys.index("configuration") == keys.index("top_k") + 1
    assert data["configuration"] == configuration.to_dict(top_k=3)


def test_single_run_report_has_no_configuration() -> None:
    configuration = build_evaluation_configuration(
        RetrievalSettings(), embedding_model=EMBEDDING, default_ts_config="spanish"
    )
    facade = RunEvaluationCliUseCase(_runner(0.01), configuration=configuration)

    data = json.loads(facade.execute(Path("x")).report_json)

    assert "configuration" not in data


def test_checker_passes_with_current_baseline_and_configured_report() -> None:
    baseline = _baseline()
    report = _report_like(baseline)
    report["configuration"] = configure(RetrievalSettings())

    result = check_regression(report, baseline, CONFIG)

    assert result.passed, result.violations


class ExplodingEmbeddingModel:
    """Embedding model whose info must not be read."""

    @property
    def model_info(self) -> EmbeddingModelInfo:
        raise AssertionError("model_info must not be read")

    def embed(self, texts: object) -> list[tuple[float, ...]]:
        raise AssertionError("embed must not be called")


class StaticEmbeddingModel(ExplodingEmbeddingModel):
    @property
    def model_info(self) -> EmbeddingModelInfo:
        return EMBEDDING


def test_bootstrap_records_reranker_digest_and_default_ts_config() -> None:
    settings = RetrievalSettings(mode=RetrievalMode.HYBRID, rerank=True)

    data = build_run_configuration(settings, StaticEmbeddingModel()).to_dict(top_k=5)

    assert data["reranker_model"]["name"] == DEFAULT_RERANKER_MODEL
    assert data["reranker_model"]["version"] == DEFAULT_RERANKER_DIGEST
    assert data["retrieval"]["lexical_ts_config"] == DEFAULT_QUESTION_TS_CONFIG
    assert data["embedding_model"]["version"] == "d" * 64


def test_bootstrap_lexical_run_does_not_query_the_embedding_model() -> None:
    settings = RetrievalSettings(mode=RetrievalMode.LEXICAL)

    data = build_run_configuration(settings, ExplodingEmbeddingModel()).to_dict(top_k=5)

    assert data["embedding_model"] is None
