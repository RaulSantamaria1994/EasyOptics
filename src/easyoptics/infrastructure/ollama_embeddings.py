"""Local Ollama adapter for the `EmbeddingModel` port (SEC-013, ADR 0012)."""

import http.client
import json
from collections.abc import Callable, Mapping, Sequence
from typing import Any

from easyoptics.domain.embeddings import EmbeddingModelInfo

# SEC-013 / T-17: the local model service is accessed exclusively on loopback.
LOCAL_OLLAMA_HOST = "127.0.0.1"
DEFAULT_OLLAMA_PORT = 11434
DEFAULT_OLLAMA_TIMEOUT_SECONDS = 120.0


class OllamaError(RuntimeError):
    """Raised when the local Ollama server returns an error or invalid payload."""


def validate_ollama_port(port: int) -> int:
    """Ensure the Ollama port is within valid TCP bounds."""
    if not 1 <= port <= 65535:
        raise ValueError(f"Ollama port must be between 1 and 65535, got {port}")
    return port


def find_ollama_model_digest(
    request_fn: Callable[[str, str, Mapping[str, Any] | None], dict[str, Any]],
    model_name: str,
) -> str | None:
    """Return the digest of `model_name` from Ollama `/api/tags`, if present."""
    tags_resp = request_fn("GET", "/api/tags", None)
    models = tags_resp.get("models")
    if not isinstance(models, list):
        return None
    for item in models:
        if not isinstance(item, Mapping):
            continue
        name = str(item.get("name", "")).strip()
        model_alias = str(item.get("model", "")).strip()
        if model_name in (name, model_alias):
            digest = item.get("digest")
            if isinstance(digest, str) and digest.strip():
                return digest.strip()
    return None


def verify_ollama_model_digest(
    request_fn: Callable[[str, str, Mapping[str, Any] | None], dict[str, Any]],
    model_name: str,
    expected_digest: str,
    *,
    role: str = "Model",
) -> None:
    """Verify `model_name` matches `expected_digest` in `/api/tags` (SEC-009)."""
    digest = find_ollama_model_digest(request_fn, model_name)
    if digest != expected_digest:
        raise OllamaError(
            f"{role} '{model_name}' has digest {digest!r}, "
            f"expected {expected_digest!r} (SEC-009)"
        )


# Connection-level failures of a reused keep-alive connection, after which the
# request is sent once more on a new connection (#192).
_STALE_CONNECTION_ERRORS = (
    http.client.RemoteDisconnected,
    http.client.CannotSendRequest,
    ConnectionResetError,
    BrokenPipeError,
)


class LocalOllamaHttpClient:
    """JSON client for the local Ollama that reuses one HTTP/1.1 connection.

    Opening a connection per call left thousands of local ports in TIME_WAIT
    during long reranked evaluations and exhausted them on Windows (#192). The
    host is fixed to loopback (SEC-013). Ollama requests are read-only, so a
    request that failed because the reused connection was closed is sent once
    more on a new one; HTTP errors are never retried.
    """

    def __init__(
        self,
        port: int,
        timeout: float,
        *,
        connection_factory: (
            Callable[[str, int, float], http.client.HTTPConnection] | None
        ) = None,
    ) -> None:
        """Initialize the client; the connection opens on the first request."""
        self._port = validate_ollama_port(port)
        self._timeout = timeout
        self._factory = connection_factory or (
            lambda host, port, timeout: http.client.HTTPConnection(
                host, port, timeout=timeout
            )
        )
        self._conn: http.client.HTTPConnection | None = None

    def close(self) -> None:
        """Close the current connection, if any."""
        if self._conn is not None:
            self._conn.close()
            self._conn = None

    def _send(
        self, method: str, path: str, body: bytes | None, headers: dict[str, str]
    ) -> tuple[int, bytes]:
        if self._conn is None:
            self._conn = self._factory(LOCAL_OLLAMA_HOST, self._port, self._timeout)
        self._conn.request(method, path, body=body, headers=headers)
        response = self._conn.getresponse()
        return response.status, response.read()

    def request(
        self, method: str, path: str, payload: Mapping[str, Any] | None
    ) -> dict[str, Any]:
        """Send one JSON request and return the decoded JSON object."""
        body: bytes | None = None
        headers: dict[str, str] = {}
        if payload is not None:
            body = json.dumps(payload).encode("utf-8")
            headers["Content-Type"] = "application/json"

        try:
            try:
                status, raw = self._send(method, path, body, headers)
            except _STALE_CONNECTION_ERRORS:
                self.close()
                status, raw = self._send(method, path, body, headers)
        except OSError as exc:
            self.close()
            raise OllamaError(
                f"Failed to connect to local Ollama at {LOCAL_OLLAMA_HOST}:"
                f"{self._port}: {exc}"
            ) from exc
        except http.client.HTTPException as exc:
            self.close()
            raise OllamaError(
                f"Invalid HTTP exchange with local Ollama for {method} {path}: {exc}"
            ) from exc

        if status >= 400:
            detail = raw.decode("utf-8", errors="replace").strip()
            raise OllamaError(
                f"Ollama returned HTTP {status} for {method} {path}: {detail}"
            )
        try:
            decoded: Any = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise OllamaError(
                f"Invalid JSON from Ollama for {method} {path}: {exc}"
            ) from exc
        if not isinstance(decoded, dict):
            raise OllamaError(
                f"Expected JSON object from Ollama for {method} {path}, "
                f"got {type(decoded).__name__}"
            )
        return decoded


class OllamaEmbeddingModel:
    """`EmbeddingModel` implementation calling local Ollama `/api/embed`."""

    def __init__(
        self,
        *,
        model_name: str,
        port: int = DEFAULT_OLLAMA_PORT,
        version: str | None = None,
        dimensions: int | None = None,
        timeout: float = DEFAULT_OLLAMA_TIMEOUT_SECONDS,
        request_fn: (
            Callable[
                [str, str, Mapping[str, Any] | None],
                dict[str, Any],
            ]
            | None
        ) = None,
    ) -> None:
        """Initialize the local Ollama embedding client."""
        cleaned_name = model_name.strip()
        if not cleaned_name:
            raise ValueError("model_name must not be empty")
        validate_ollama_port(port)
        if timeout <= 0:
            raise ValueError("timeout must be positive")
        if dimensions is not None and dimensions <= 0:
            raise ValueError("dimensions must be a positive integer")

        cleaned_version = version.strip() if version is not None else None
        if version is not None and not cleaned_version:
            raise ValueError("version must not be blank when provided")

        self._model_name = cleaned_name
        self._port = port
        self._timeout = timeout
        self._explicit_version = cleaned_version
        self._explicit_dimensions = dimensions
        self._request_fn = (
            request_fn or LocalOllamaHttpClient(self._port, self._timeout).request
        )
        self._cached_info: EmbeddingModelInfo | None = (
            EmbeddingModelInfo(
                provider="ollama",
                name=cleaned_name,
                version=cleaned_version,
                dimensions=dimensions,
            )
            if cleaned_version is not None and dimensions is not None
            else None
        )

    @property
    def model_info(self) -> EmbeddingModelInfo:
        """Return model metadata, resolving version/dimensions from Ollama if needed."""
        if self._cached_info is None:
            resolved_version = self._explicit_version or self._resolve_version()
            resolved_dims = (
                self._explicit_dimensions
                if self._explicit_dimensions is not None
                else self._probe_dimensions()
            )
            self._cached_info = EmbeddingModelInfo(
                provider="ollama",
                name=self._model_name,
                version=resolved_version,
                dimensions=resolved_dims,
            )
        return self._cached_info

    def _resolve_version(self) -> str:
        digest = find_ollama_model_digest(self._request_fn, self._model_name)
        return digest if digest is not None else self._model_name

    def _probe_dimensions(self) -> int:
        vectors = self._call_embed(["dimension probe"])
        dims = len(vectors[0])
        if dims <= 0:
            raise OllamaError(
                f"Ollama model '{self._model_name}' returned an empty vector"
            )
        return dims

    def _call_embed(self, texts: Sequence[str]) -> list[tuple[float, ...]]:
        payload = {"model": self._model_name, "input": list(texts)}
        resp = self._request_fn("POST", "/api/embed", payload)
        raw_embeddings = resp.get("embeddings")
        if not isinstance(raw_embeddings, list) or len(raw_embeddings) != len(texts):
            got = len(raw_embeddings) if isinstance(raw_embeddings, list) else "invalid"
            raise OllamaError(
                f"Ollama /api/embed returned {got} embeddings for {len(texts)} inputs"
            )
        parsed: list[tuple[float, ...]] = []
        for idx, vec in enumerate(raw_embeddings):
            if not isinstance(vec, list) or not vec:
                raise OllamaError(
                    f"Ollama embedding at index {idx} is empty or invalid"
                )
            floats: list[float] = []
            for value in vec:
                if isinstance(value, bool) or not isinstance(value, int | float):
                    raise OllamaError(
                        f"Ollama embedding at index {idx} contains non-numeric value"
                    )
                floats.append(float(value))
            parsed.append(tuple(floats))
        return parsed

    def embed(self, texts: Sequence[str]) -> list[tuple[float, ...]]:
        """Encode each text into a vector matching `model_info.dimensions`."""
        if not texts:
            return []
        expected_dims = self.model_info.dimensions
        vectors = self._call_embed(texts)
        for idx, vec in enumerate(vectors):
            if len(vec) != expected_dims:
                raise OllamaError(
                    f"Ollama embedding at index {idx} has dimension {len(vec)}, "
                    f"expected {expected_dims}"
                )
        return vectors
