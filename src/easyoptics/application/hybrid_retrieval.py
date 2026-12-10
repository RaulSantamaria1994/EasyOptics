"""Hybrid retrieval: reciprocal rank fusion of two rankings (#176, ADR 0004).

Method: Cormack, Clarke and Büttcher, "Reciprocal Rank Fusion outperforms
Condorcet and individual Rank Learning Methods", SIGIR 2009, pp. 758-759,
doi:10.1145/1571941.1572114. Each fragment scores sum(w_r / (k + rank_r)) over
the rankings it appears in; the authors fixed k = 60. The per-ranking weight is
an extension of the paper, 1.0 by default (decision 2 of #176).
"""

import math
from collections.abc import Sequence
from dataclasses import dataclass, replace
from enum import StrEnum

from easyoptics.application.reranking import DEFAULT_RERANK_CANDIDATES
from easyoptics.domain.embeddings import EmbeddingModelInfo
from easyoptics.domain.evaluation import (
    ChunkRetriever,
    EvaluationConfiguration,
    LanguageModelInfo,
    RerankerConfiguration,
    RetrievalConfiguration,
    RetrievedChunk,
)

RRF_K = 60
DEFAULT_CANDIDATES = 50
DEFAULT_LEXICAL_WEIGHT = 1.0


class RetrievalMode(StrEnum):
    """Retrieval variants `easyoptics-eval run` can evaluate (decision 5)."""

    VECTOR = "vector"
    LEXICAL = "lexical"
    HYBRID = "hybrid"


class RerankInstruction(StrEnum):
    """Reranker instructions `easyoptics-eval run` can use (#177)."""

    DOMAIN = "domain"
    OFFICIAL = "official"


@dataclass(frozen=True, slots=True)
class RetrievalSettings:
    """Retrieval options selected on the command line."""

    mode: RetrievalMode = RetrievalMode.VECTOR
    embedding_model: str | None = None
    embedding_version: str | None = None
    embedding_dimensions: int | None = None
    use_active_model: bool = False
    candidates: int = DEFAULT_CANDIDATES
    lexical_weight: float = DEFAULT_LEXICAL_WEIGHT
    lexical_ts_config: str | None = None
    rerank: bool = False
    rerank_candidates: int = DEFAULT_RERANK_CANDIDATES
    rerank_instruction: RerankInstruction = RerankInstruction.DOMAIN


def _validate_weight(weight: float) -> None:
    if not math.isfinite(weight) or weight < 0:
        raise ValueError("weights must be finite and non-negative")


def reciprocal_rank_fusion(
    rankings: Sequence[Sequence[RetrievedChunk]],
    *,
    weights: Sequence[float] | None = None,
    k: int = RRF_K,
    top_k: int,
) -> tuple[RetrievedChunk, ...]:
    """Fuse rankings by `chunk_id` with weighted reciprocal rank fusion.

    Ranks start at 1 in each input ranking. The fused score replaces each
    chunk's score. Ties are broken by the lower `chunk_id`, so the result is
    deterministic. A chunk repeated within one ranking counts at its best rank.
    """
    if top_k <= 0:
        raise ValueError("top_k must be a positive integer")
    if k < 0:
        raise ValueError("k must be a non-negative integer")
    resolved = [1.0] * len(rankings) if weights is None else list(weights)
    if len(resolved) != len(rankings):
        raise ValueError("weights must have one entry per ranking")
    for weight in resolved:
        _validate_weight(weight)

    scores: dict[int, float] = {}
    chunks: dict[int, RetrievedChunk] = {}
    for ranking, weight in zip(rankings, resolved, strict=True):
        seen: set[int] = set()
        for rank, chunk in enumerate(ranking, start=1):
            if chunk.chunk_id is None:
                raise ValueError("every retrieved chunk needs a chunk_id to fuse")
            if chunk.chunk_id in seen:
                continue
            seen.add(chunk.chunk_id)
            scores[chunk.chunk_id] = scores.get(chunk.chunk_id, 0.0) + weight / (
                k + rank
            )
            chunks.setdefault(chunk.chunk_id, chunk)

    ordered = sorted(scores, key=lambda chunk_id: (-scores[chunk_id], chunk_id))
    return tuple(
        replace(chunks[chunk_id], score=scores[chunk_id])
        for chunk_id in ordered[:top_k]
    )


class HybridRetriever:
    """`ChunkRetriever` fusing a vector and a lexical retriever with RRF.

    Both retrievers apply the same status and retirement filters before the
    fusion (#174, #175).
    """

    def __init__(
        self,
        vector: ChunkRetriever,
        lexical: ChunkRetriever,
        *,
        candidates: int = DEFAULT_CANDIDATES,
        lexical_weight: float = DEFAULT_LEXICAL_WEIGHT,
        k: int = RRF_K,
    ) -> None:
        """Initialize with both retrievers and the fusion parameters."""
        if candidates <= 0:
            raise ValueError("candidates must be a positive integer")
        _validate_weight(lexical_weight)
        if k < 0:
            raise ValueError("k must be a non-negative integer")
        self._vector = vector
        self._lexical = lexical
        self._candidates = candidates
        self._lexical_weight = lexical_weight
        self._k = k

    def retrieve(self, query: str, *, top_k: int) -> tuple[RetrievedChunk, ...]:
        """Return the top-k fused chunks for `query`."""
        if top_k <= 0:
            raise ValueError("top_k must be a positive integer")
        size = max(self._candidates, top_k)
        vector_ranking = self._vector.retrieve(query, top_k=size)
        lexical_ranking = self._lexical.retrieve(query, top_k=size)
        return reciprocal_rank_fusion(
            (vector_ranking, lexical_ranking),
            weights=(1.0, self._lexical_weight),
            k=self._k,
            top_k=top_k,
        )


# Reasons for the components the run did not use (#183).
NO_EMBEDDING_FOR_LEXICAL = "lexical retrieval uses no embedding model"
NO_EMBEDDING_CONFIGURED = "no embedding model configured: retrieval not measured"
NO_RERANK = "the run did not use --rerank"
NO_GENERATION = "the run did not use --answers"
NO_JUDGE = "the run did not use --answers"
NO_PROMPTS = "no prompt is used without --answers"


def build_evaluation_configuration(
    settings: RetrievalSettings,
    *,
    embedding_model: EmbeddingModelInfo | None,
    reranker_name: str | None = None,
    reranker_version: str | None = None,
    default_ts_config: str,
    generation_model: LanguageModelInfo | None = None,
    judge_model: LanguageModelInfo | None = None,
    prompts_version: str | None = None,
) -> EvaluationConfiguration:
    """Return the configuration an `easyoptics-eval run` used (#183).

    `embedding_model` is the model the run was given; it is left out for the
    lexical variant, which does not use it. `default_ts_config` is the text
    search configuration applied when the command line does not choose one.
    The reranker is recorded only with `--rerank`; the generation and judge
    models and the prompts, only with `--answers` (#184).
    """
    reasons: dict[str, str] = {}
    if generation_model is None:
        reasons["generation_model"] = NO_GENERATION
    if judge_model is None:
        reasons["judge_model"] = NO_JUDGE
    if prompts_version is None:
        reasons["prompts_version"] = NO_PROMPTS
    hybrid = settings.mode is RetrievalMode.HYBRID
    uses_lexical = settings.mode is not RetrievalMode.VECTOR
    retrieval = RetrievalConfiguration(
        method=settings.mode.value,
        use_active_model=settings.use_active_model,
        candidates=settings.candidates if hybrid else None,
        lexical_weight=settings.lexical_weight if hybrid else None,
        lexical_ts_config=(settings.lexical_ts_config or default_ts_config)
        if uses_lexical
        else None,
    )

    embedding = embedding_model
    if settings.mode is RetrievalMode.LEXICAL:
        embedding = None
        reasons["embedding_model"] = NO_EMBEDDING_FOR_LEXICAL
    elif embedding is None:
        reasons["embedding_model"] = NO_EMBEDDING_CONFIGURED

    reranker = None
    if settings.rerank:
        if reranker_name is None:
            raise ValueError("--rerank needs the reranker model name")
        reranker = RerankerConfiguration(
            name=reranker_name,
            version=reranker_version,
            candidates=settings.rerank_candidates,
            instruction=settings.rerank_instruction.value,
        )
    else:
        reasons["reranker_model"] = NO_RERANK

    return EvaluationConfiguration(
        retrieval=retrieval,
        embedding_model=embedding,
        reranker_model=reranker,
        generation_model=generation_model,
        judge_model=judge_model,
        prompts_version=prompts_version,
        not_applicable_reason=reasons,
    )
