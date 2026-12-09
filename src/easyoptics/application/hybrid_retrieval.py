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
from easyoptics.domain.evaluation import ChunkRetriever, RetrievedChunk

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
