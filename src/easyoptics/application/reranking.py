"""Reranking of the best candidates of a retriever (#177, ADR 0004)."""

from easyoptics.domain.evaluation import ChunkRetriever, Reranker, RetrievedChunk

# Default chosen by the human in #177: 20 candidates exceeded NFR-006 (p95 of
# 1 s or less) on the reference machine; the final value is fixed in #178.
DEFAULT_RERANK_CANDIDATES = 10


class RerankingRetriever:
    """`ChunkRetriever` reordering the top candidates of another retriever."""

    def __init__(
        self,
        base: ChunkRetriever,
        reranker: Reranker,
        *,
        candidates: int = DEFAULT_RERANK_CANDIDATES,
    ) -> None:
        """Initialize with the base retriever, the reranker and the pool size."""
        if candidates <= 0:
            raise ValueError("candidates must be a positive integer")
        self._base = base
        self._reranker = reranker
        self._candidates = candidates

    def retrieve(self, query: str, *, top_k: int) -> tuple[RetrievedChunk, ...]:
        """Return the top-k candidates after reranking."""
        if top_k <= 0:
            raise ValueError("top_k must be a positive integer")
        pool = self._base.retrieve(query, top_k=max(self._candidates, top_k))
        if not pool:
            return ()
        return self._reranker.rerank(query, pool, top_k=top_k)
