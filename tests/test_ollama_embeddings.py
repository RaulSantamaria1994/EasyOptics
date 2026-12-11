import io
from collections.abc import Mapping, Sequence
from typing import Any

import pytest

from easyoptics.application.embeddings import EmbedExistingCorpusUseCase
from easyoptics.bootstrap import (
    EMBEDDING_DIMENSIONS_VAR,
    EMBEDDING_MODEL_VAR,
    EMBEDDING_VERSION_VAR,
    OLLAMA_PORT_VAR,
    build_embedding_model_from_env,
    load_ollama_port,
    load_query_database_url,
)
from easyoptics.domain.embeddings import (
    ChunkForEmbedding,
    DocumentVersionTarget,
    EmbeddingModelInfo,
    EmbeddingModelStatus,
    GeneratedChunkEmbedding,
)
from easyoptics.infrastructure.lexical_retriever import PostgresLexicalRetriever
from easyoptics.infrastructure.ollama_embeddings import (
    LOCAL_OLLAMA_HOST,
    OllamaEmbeddingModel,
    OllamaError,
)
from easyoptics.infrastructure.vector_retriever import (
    PostgresVectorRetriever,
    vector_search_sql,
)
from easyoptics.presentation.cli import execute_cli


def test_ollama_embedding_model_explicit_and_batch_embed() -> None:
    calls: list[tuple[str, str, Mapping[str, Any] | None]] = []

    def fake_request(
        method: str, path: str, payload: Mapping[str, Any] | None
    ) -> dict[str, Any]:
        calls.append((method, path, payload))
        return {"embeddings": [[0.1, 0.2, 0.3], [0.4, 0.5, 0.6]]}

    model = OllamaEmbeddingModel(
        model_name="bge-m3:latest",
        port=11434,
        version="v1.0",
        dimensions=3,
        request_fn=fake_request,
    )

    assert model.model_info == EmbeddingModelInfo(
        provider="ollama",
        name="bge-m3:latest",
        version="v1.0",
        dimensions=3,
    )
    assert model.embed([]) == []
    assert calls == []

    vectors = model.embed(["hola", "dry eye"])
    assert vectors == [(0.1, 0.2, 0.3), (0.4, 0.5, 0.6)]
    assert calls == [
        ("POST", "/api/embed", {"model": "bge-m3:latest", "input": ["hola", "dry eye"]})
    ]


def test_ollama_embedding_model_resolves_digest_and_probes_dimensions() -> None:
    def fake_request(
        method: str, path: str, payload: Mapping[str, Any] | None
    ) -> dict[str, Any]:
        if method == "GET" and path == "/api/tags":
            return {
                "models": [
                    {
                        "name": "bge-m3:latest",
                        "model": "bge-m3:latest",
                        "digest": "sha256:abc123",
                    }
                ]
            }
        if method == "POST" and path == "/api/embed":
            inputs = payload["input"] if payload is not None else []
            return {"embeddings": [[1.0, 2.0, 3.0, 4.0] for _ in inputs]}
        raise AssertionError(f"Unexpected call: {method} {path}")

    model = OllamaEmbeddingModel(model_name="bge-m3:latest", request_fn=fake_request)
    info = model.model_info
    assert info.provider == "ollama"
    assert info.name == "bge-m3:latest"
    assert info.version == "sha256:abc123"
    assert info.dimensions == 4


def test_ollama_embedding_model_validation_and_error_cases() -> None:
    with pytest.raises(ValueError, match="model_name"):
        OllamaEmbeddingModel(model_name="   ")
    with pytest.raises(ValueError, match="port"):
        OllamaEmbeddingModel(model_name="bge-m3", port=0)
    with pytest.raises(ValueError, match="timeout"):
        OllamaEmbeddingModel(model_name="bge-m3", timeout=0)
    with pytest.raises(ValueError, match="dimensions"):
        OllamaEmbeddingModel(model_name="bge-m3", dimensions=0)

    wrong_dims = OllamaEmbeddingModel(
        model_name="bge-m3",
        version="1",
        dimensions=3,
        request_fn=lambda _m, _p, _b: {"embeddings": [[1.0, 2.0]]},
    )
    with pytest.raises(OllamaError, match="dimension 2, expected 3"):
        wrong_dims.embed(["text"])

    wrong_count = OllamaEmbeddingModel(
        model_name="bge-m3",
        version="1",
        dimensions=2,
        request_fn=lambda _m, _p, _b: {"embeddings": []},
    )
    with pytest.raises(OllamaError, match="returned 0 embeddings"):
        wrong_count.embed(["text"])

    bool_value = OllamaEmbeddingModel(
        model_name="bge-m3",
        version="1",
        dimensions=1,
        request_fn=lambda _m, _p, _b: {"embeddings": [[True]]},
    )
    with pytest.raises(OllamaError, match="non-numeric"):
        bool_value.embed(["text"])

    assert LOCAL_OLLAMA_HOST == "127.0.0.1"


def test_bootstrap_helpers_enforce_localhost_and_query_role() -> None:
    assert load_ollama_port({}) == 11434
    assert load_ollama_port({OLLAMA_PORT_VAR: "11435"}) == 11435
    with pytest.raises(SystemExit, match=OLLAMA_PORT_VAR):
        load_ollama_port({OLLAMA_PORT_VAR: "70000"})

    url = load_query_database_url(
        {
            "DATABASE_URL": "postgresql+psycopg://owner:secret@127.0.0.1:5432/easyoptics",
            "EASYOPTICS_QUERY_DB_PASSWORD": "qpass",
        }
    )
    assert url.username == "easyoptics_query"
    assert url.password == "qpass"

    assert build_embedding_model_from_env({}) is None
    model = build_embedding_model_from_env(
        {
            EMBEDDING_MODEL_VAR: "bge-m3",
            EMBEDDING_VERSION_VAR: "v2",
            EMBEDDING_DIMENSIONS_VAR: "1024",
            OLLAMA_PORT_VAR: "11439",
        }
    )
    assert model is not None
    assert model.model_info == EmbeddingModelInfo(
        provider="ollama", name="bge-m3", version="v2", dimensions=1024
    )

    with pytest.raises(SystemExit, match=EMBEDDING_DIMENSIONS_VAR):
        build_embedding_model_from_env(
            {EMBEDDING_MODEL_VAR: "bge-m3", EMBEDDING_DIMENSIONS_VAR: "abc"}
        )


class _InMemoryEmbeddingStore:
    def __init__(self) -> None:
        self.versions = [
            DocumentVersionTarget(1, "src-a", "published"),
            DocumentVersionTarget(2, "src-b", "staging"),
        ]
        self.chunks = {
            1: (ChunkForEmbedding(10, "hello", "h1"),),
            2: (ChunkForEmbedding(20, "world", "h2"),),
        }
        self.saved: dict[int, tuple[float, ...]] = {}
        self.activated_ids: list[int] = []

    def ensure_model(
        self,
        info: EmbeddingModelInfo,
        *,
        status: EmbeddingModelStatus = EmbeddingModelStatus.BUILDING,
    ) -> int:
        return 7

    def copy_reusable_embeddings(
        self, source_id: str, document_version_id: int, model_id: int
    ) -> int:
        return 0

    def list_chunks_needing_embeddings(
        self, document_version_id: int, model_id: int
    ) -> tuple[ChunkForEmbedding, ...]:
        return tuple(
            c for c in self.chunks[document_version_id] if c.chunk_id not in self.saved
        )

    def save_chunk_embeddings(
        self, model_id: int, items: Sequence[GeneratedChunkEmbedding]
    ) -> int:
        for item in items:
            self.saved[item.chunk_id] = item.embedding
        return len(items)

    def list_document_versions(
        self,
        *,
        source_id: str | None = None,
        statuses: Sequence[str] | None = None,
    ) -> tuple[DocumentVersionTarget, ...]:
        allowed = set(statuses or ("staging", "validated", "reviewed", "published"))
        return tuple(
            v
            for v in self.versions
            if v.status in allowed and (source_id is None or v.source_id == source_id)
        )

    def activate_model(self, model_id: int) -> None:
        self.activated_ids.append(model_id)


def test_cli_embed_subcommand_is_idempotent_and_supports_activate() -> None:
    store = _InMemoryEmbeddingStore()
    fake_model = OllamaEmbeddingModel(
        model_name="bge-m3",
        version="v1",
        dimensions=2,
        request_fn=lambda _m, _p, b: {
            "embeddings": [[1.0, 0.0] for _ in b["input"]]  # type: ignore[index]
        },
    )
    use_case = EmbedExistingCorpusUseCase(
        model=fake_model,
        embedding_repository=store,
        target_repository=store,
    )

    out1 = io.StringIO()
    code1 = execute_cli(
        ["embed", "--model", "bge-m3", "--status", "published", "--activate"],
        ingest_use_case=lambda: None,  # type: ignore[arg-type, return-value]
        embed_use_case=lambda _m, _v, _d: use_case,
        stdout=out1,
        stderr=io.StringIO(),
    )
    assert code1 == 0
    assert "versions=1, generated=1, reused=0" in out1.getvalue()
    assert "activated=True" in out1.getvalue()
    assert store.activated_ids == [7]

    out2 = io.StringIO()
    code2 = execute_cli(
        ["embed", "--model", "bge-m3"],
        ingest_use_case=lambda: None,  # type: ignore[arg-type, return-value]
        embed_use_case=lambda _m, _v, _d: use_case,
        stdout=out2,
        stderr=io.StringIO(),
    )
    assert code2 == 0
    assert "versions=2, generated=1, reused=0" in out2.getvalue()


def test_vector_retriever_validates_top_k_and_blank_query() -> None:
    fake_model = OllamaEmbeddingModel(
        model_name="bge-m3",
        version="v1",
        dimensions=2,
        request_fn=lambda _m, _p, _b: pytest.fail(
            "Should not call embed on blank query"
        ),
    )
    retriever = PostgresVectorRetriever(
        engine=None,  # type: ignore[arg-type]
        embedding_model=fake_model,
    )
    with pytest.raises(ValueError, match="top_k"):
        retriever.retrieve("dry eye", top_k=0)
    assert retriever.retrieve("   ", top_k=5) == ()


@pytest.mark.parametrize("dimensions", [0, -3, True, "1024", 1.5])
def test_vector_search_sql_rejects_invalid_dimensions(dimensions: object) -> None:
    with pytest.raises((TypeError, ValueError)):
        vector_search_sql(dimensions)  # type: ignore[arg-type]


def test_vector_search_sql_matches_the_hnsw_expression_index() -> None:
    sql = vector_search_sql(1024).text
    assert sql.count("ce.embedding::vector(1024)") == 2
    assert sql.count("CAST(:query_embedding AS vector(1024))") == 2
    order_by = sql.split("ORDER BY", 1)[1]
    assert "c.id" not in order_by
    assert ":model_id" in sql and ":top_k" in sql


def test_lexical_retriever_validates_config_top_k_and_blank_query() -> None:
    with pytest.raises(ValueError, match="ts_config"):
        PostgresLexicalRetriever(None, ts_config="german")  # type: ignore[arg-type]
    retriever = PostgresLexicalRetriever(None)  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="top_k"):
        retriever.retrieve("dry eye", top_k=0)
    assert retriever.retrieve("   ", top_k=5) == ()
