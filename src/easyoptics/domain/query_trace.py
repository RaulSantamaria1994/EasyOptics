"""Domain entity and port for local API query traces (metadata only, SEC-008)."""

from dataclasses import dataclass
from datetime import datetime
from typing import Protocol, Self

from easyoptics.domain.answering import AbstentionReason
from easyoptics.domain.evaluation import ResponseType, RetrievedChunk


@dataclass(frozen=True, slots=True)
class TracedSource:
    """Citation fields of a retrieved fragment, without body text."""

    source_id: str
    section_path: tuple[str, ...]
    page_start: int
    page_end: int


def traced_source_from_chunk(chunk: RetrievedChunk) -> TracedSource:
    """Copy the citation fields of `chunk`, omitting score, id and content."""
    return TracedSource(
        source_id=chunk.source_id,
        section_path=chunk.section_path,
        page_start=chunk.page_start,
        page_end=chunk.page_end,
    )


@dataclass(frozen=True, slots=True)
class QueryTrace:
    """Metadata for one `POST /questions` (no question or answer body)."""

    recorded_at: datetime
    response_type: ResponseType | None = None
    abstention_reason: AbstentionReason | None = None
    sources: tuple[TracedSource, ...] = ()
    embedding_name: str | None = None
    embedding_version: str | None = None
    generation_model: str | None = None
    input_tokens: int | None = None
    output_tokens: int | None = None
    retrieval_latency_ms: float | None = None
    generation_latency_ms: float | None = None

    @classmethod
    def rejected_request(cls, recorded_at: datetime) -> Self:
        """Trace for a request rejected by HTTP 422 validation."""
        return cls(recorded_at=recorded_at)


class QueryTraceRecorder(Protocol):
    """Port that persists one `QueryTrace` per API question (infrastructure)."""

    def record(self, trace: QueryTrace) -> None:
        """Append `trace` to the configured local store."""
        ...
