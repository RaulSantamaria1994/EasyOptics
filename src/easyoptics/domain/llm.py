"""Domain entities and port for LLM text generation (ADR 0006, HU-004-03)."""

import math
from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum
from typing import Protocol


class ChatRole(StrEnum):
    """Supported message roles for an `LLMClient` prompt."""

    SYSTEM = "system"
    USER = "user"
    ASSISTANT = "assistant"


@dataclass(frozen=True, slots=True)
class ChatMessage:
    """Single message sent to an `LLMClient`."""

    role: ChatRole
    content: str

    def __post_init__(self) -> None:
        """Validate non-empty message content."""
        if not self.content.strip():
            raise ValueError("message content must not be empty")


@dataclass(frozen=True, slots=True)
class TokenUsage:
    """Token counts and optional cost reported by an `LLMClient`."""

    input_tokens: int
    output_tokens: int
    cost_usd: float | None = None

    def __post_init__(self) -> None:
        """Validate non-negative token counts and optional cost."""
        if isinstance(self.input_tokens, bool) or self.input_tokens < 0:
            raise ValueError("input_tokens must be a non-negative integer")
        if isinstance(self.output_tokens, bool) or self.output_tokens < 0:
            raise ValueError("output_tokens must be a non-negative integer")
        if self.cost_usd is not None and (
            isinstance(self.cost_usd, bool)
            or not math.isfinite(self.cost_usd)
            or self.cost_usd < 0.0
        ):
            raise ValueError("cost_usd must be finite and non-negative")

    @property
    def total_tokens(self) -> int:
        """Return the sum of input and output tokens."""
        return self.input_tokens + self.output_tokens


@dataclass(frozen=True, slots=True)
class LLMResponse:
    """Generated text, model identifier, and token usage returned by `LLMClient`."""

    content: str
    model: str
    usage: TokenUsage
    finish_reason: str | None = None

    def __post_init__(self) -> None:
        """Validate non-empty model identifier."""
        if not self.model.strip():
            raise ValueError("model must not be empty")


class LLMClient(Protocol):
    """Port implemented by LLM provider adapters in `infrastructure` (ADR 0006)."""

    @property
    def model_name(self) -> str:
        """Return the configured model identifier."""
        ...

    def generate(
        self,
        messages: Sequence[ChatMessage],
        *,
        max_tokens: int,
        temperature: float = 0.0,
    ) -> LLMResponse:
        """Generate a completion for `messages` within `max_tokens`."""
        ...
