"""Local Ollama adapter for the `Reranker` port (#177, ADR 0012, SEC-009, SEC-013).

The model is `Qwen/Qwen3-Reranker-0.6B` (revision e61197e…, Apache-2.0),
converted to GGUF and imported into the local Ollama (ADR 0012, annex). Ollama
has no rerank endpoint, so each candidate is scored as in the model card's
`transformers` example: the official prompt is sent raw to `/api/generate` for
one token, and the score is softmax(logit_yes, logit_no), computed from the
returned top log-probabilities.
"""

import math
from collections.abc import Callable, Mapping, Sequence
from dataclasses import replace
from typing import Any

from easyoptics.domain.evaluation import RetrievedChunk
from easyoptics.infrastructure.ollama_embeddings import (
    DEFAULT_OLLAMA_PORT,
    DEFAULT_OLLAMA_TIMEOUT_SECONDS,
    OllamaError,
    _default_http_json_request,
    validate_ollama_port,
)

# Model imported in #177; its Ollama digest is checked before first use.
DEFAULT_RERANKER_MODEL = "easyoptics-qwen3-reranker:0.6b-e61197e-f16"
DEFAULT_RERANKER_DIGEST = (
    "b7648cc79829666b374ee71c7ccf0c4a466bc45ac43664fc80a66c26c65e6d3d"
)

# Prompt of the model card (Qwen3-Reranker-0.6B README, `transformers` usage).
_PREFIX = (
    "<|im_start|>system\nJudge whether the Document meets the requirements based "
    'on the Query and the Instruct provided. Note that the answer can only be "yes" '
    'or "no".<|im_end|>\n<|im_start|>user\n'
)
_SUFFIX = "<|im_end|>\n<|im_start|>assistant\n<think>\n\n</think>\n\n"

OFFICIAL_INSTRUCTION = (
    "Given a web search query, retrieve relevant passages that answer the query"
)
# Default chosen by the human in #177; #178 compares it with the official one.
DOMAIN_INSTRUCTION = (
    "Given a question from an eye care professional, in Spanish or English, "
    "retrieve clinical guideline passages that answer the question"
)

# Most alternatives Ollama returns per position (`top_logprobs`, 0-20).
_TOP_LOGPROBS = 20


def neutralize_special_markers(text: str) -> str:
    """Break chat-template markers so input text cannot close the prompt.

    The prompt is sent raw, so `<|im_end|>` inside a question or a fragment
    could end the user turn. A zero-width space between `<` and `|`, and between
    `|` and `>`, keeps the text readable but no longer matches a special token.
    """
    return text.replace("<|", "<​|").replace("|>", "|​>")


def build_prompt(instruction: str, query: str, document: str) -> str:
    """Return the raw prompt of the model card for one query-document pair."""
    body = (
        f"<Instruct>: {neutralize_special_markers(instruction)}\n"
        f"<Query>: {neutralize_special_markers(query)}\n"
        f"<Document>: {neutralize_special_markers(document)}"
    )
    return _PREFIX + body + _SUFFIX


def score_from_top_logprobs(top_logprobs: Sequence[Mapping[str, Any]]) -> float:
    """Return P(yes) / (P(yes) + P(no)) from one position's top log-probabilities.

    A token missing from the top list has a probability below every listed
    one; it is treated as zero. If both are missing the pair scores 0.
    """
    found: dict[str, float] = {}
    for item in top_logprobs:
        token = item.get("token")
        logprob = item.get("logprob")
        if token in ("yes", "no") and token not in found:
            if isinstance(logprob, bool) or not isinstance(logprob, int | float):
                raise OllamaError("Ollama returned a non-numeric logprob")
            found[str(token)] = float(logprob)
    if not found:
        return 0.0
    if "yes" not in found:
        return 0.0
    if "no" not in found:
        return 1.0
    peak = max(found["yes"], found["no"])
    yes = math.exp(found["yes"] - peak)
    no = math.exp(found["no"] - peak)
    return yes / (yes + no)


class OllamaReranker:
    """`Reranker` calling a local Ollama reranker model once per candidate."""

    def __init__(
        self,
        *,
        model_name: str = DEFAULT_RERANKER_MODEL,
        expected_digest: str | None = DEFAULT_RERANKER_DIGEST,
        instruction: str = DOMAIN_INSTRUCTION,
        port: int = DEFAULT_OLLAMA_PORT,
        timeout: float = DEFAULT_OLLAMA_TIMEOUT_SECONDS,
        request_fn: (
            Callable[[str, str, Mapping[str, Any] | None], dict[str, Any]] | None
        ) = None,
    ) -> None:
        """Initialize the client; the model digest is verified on first use."""
        if not model_name.strip():
            raise ValueError("model_name must not be empty")
        if not instruction.strip():
            raise ValueError("instruction must not be empty")
        validate_ollama_port(port)
        if timeout <= 0:
            raise ValueError("timeout must be positive")
        self._model_name = model_name.strip()
        self._expected_digest = expected_digest
        self._instruction = instruction.strip()
        self._port = port
        self._timeout = timeout
        self._request_fn = request_fn or (
            lambda method, path, payload: _default_http_json_request(
                self._port, method, path, payload, self._timeout
            )
        )
        self._verified = expected_digest is None

    def _verify_digest(self) -> None:
        if self._verified:
            return
        models = self._request_fn("GET", "/api/tags", None).get("models")
        digest = None
        if isinstance(models, list):
            for item in models:
                if isinstance(item, Mapping) and self._model_name in (
                    str(item.get("name", "")),
                    str(item.get("model", "")),
                ):
                    digest = item.get("digest")
                    break
        if digest != self._expected_digest:
            raise OllamaError(
                f"Reranker model '{self._model_name}' has digest {digest!r}, "
                f"expected {self._expected_digest!r} (SEC-009)"
            )
        self._verified = True

    def score(self, query: str, document: str) -> float:
        """Return the relevance of `document` to `query`, between 0 and 1."""
        self._verify_digest()
        payload = {
            "model": self._model_name,
            "prompt": build_prompt(self._instruction, query, document),
            "raw": True,
            "stream": False,
            "logprobs": True,
            "top_logprobs": _TOP_LOGPROBS,
            "options": {"num_predict": 1, "temperature": 0},
        }
        response = self._request_fn("POST", "/api/generate", payload)
        logprobs = response.get("logprobs")
        if not isinstance(logprobs, list) or not logprobs:
            raise OllamaError("Ollama /api/generate returned no logprobs")
        first = logprobs[0]
        top = first.get("top_logprobs") if isinstance(first, Mapping) else None
        if not isinstance(top, list):
            raise OllamaError("Ollama /api/generate returned no top_logprobs")
        return score_from_top_logprobs(top)

    def rerank(
        self, query: str, chunks: Sequence[RetrievedChunk], *, top_k: int
    ) -> tuple[RetrievedChunk, ...]:
        """Score every chunk and return the top-k, ties kept in input order."""
        if top_k <= 0:
            raise ValueError("top_k must be a positive integer")
        scored: list[tuple[float, int, RetrievedChunk]] = []
        for position, chunk in enumerate(chunks):
            if chunk.content is None:
                raise ValueError("every chunk needs its content to be reranked")
            scored.append((self.score(query, chunk.content), position, chunk))
        scored.sort(key=lambda item: (-item[0], item[1]))
        return tuple(replace(chunk, score=value) for value, _, chunk in scored[:top_k])
