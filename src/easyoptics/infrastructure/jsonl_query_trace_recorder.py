"""Append-only JSONL writer for `QueryTrace` (local file, stdlib only)."""

import json
from pathlib import Path

from easyoptics.domain.query_trace import QueryTrace, TracedSource


def _source_payload(source: TracedSource) -> dict[str, object]:
    return {
        "source_id": source.source_id,
        "section_path": list(source.section_path),
        "page_start": source.page_start,
        "page_end": source.page_end,
    }


def _trace_payload(trace: QueryTrace) -> dict[str, object]:
    payload: dict[str, object] = {
        "recorded_at": trace.recorded_at.isoformat(),
        "status": trace.status.value,
    }
    if trace.response_type is not None:
        payload["response_type"] = trace.response_type.value
    if trace.abstention_reason is not None:
        payload["abstention_reason"] = trace.abstention_reason.value
    if trace.sources:
        payload["sources"] = [_source_payload(source) for source in trace.sources]
    models: dict[str, object] = {}
    if trace.embedding_name is not None and trace.embedding_version is not None:
        models["embedding"] = {
            "name": trace.embedding_name,
            "version": trace.embedding_version,
        }
    if trace.generation_model is not None:
        models["generation"] = trace.generation_model
    if models:
        payload["models"] = models
    if trace.input_tokens is not None and trace.output_tokens is not None:
        payload["tokens"] = {
            "generation": {
                "input_tokens": trace.input_tokens,
                "output_tokens": trace.output_tokens,
            }
        }
    latency_ms: dict[str, float] = {}
    if trace.retrieval_latency_ms is not None:
        latency_ms["retrieval"] = trace.retrieval_latency_ms
    if trace.generation_latency_ms is not None:
        latency_ms["generation"] = trace.generation_latency_ms
    if latency_ms:
        payload["latency_ms"] = latency_ms
    return payload


class JsonlQueryTraceRecorder:
    """Writes `queries.jsonl` under a local directory (append, flush per line)."""

    def __init__(self, trace_dir: Path) -> None:
        """Initialize with the directory that will hold `queries.jsonl`."""
        self._path = trace_dir / "queries.jsonl"

    def record(self, trace: QueryTrace) -> None:
        """Append one JSON line for `trace`, creating the directory if needed."""
        self._path.parent.mkdir(parents=True, exist_ok=True)
        line = json.dumps(_trace_payload(trace), ensure_ascii=False)
        with self._path.open("a", encoding="utf-8") as handle:
            handle.write(line)
            handle.write("\n")
            handle.flush()
