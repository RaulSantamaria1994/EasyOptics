"""Domain entities for cited answers to guideline questions (HU-004-04, #179)."""

from dataclasses import dataclass

from easyoptics.domain.evaluation import CitedReference, RetrievedChunk
from easyoptics.domain.llm import TokenUsage


@dataclass(frozen=True, slots=True)
class AnswerRequest:
    """Question asked by a professional about the guidelines."""

    question: str

    def __post_init__(self) -> None:
        """Validate a non-empty question."""
        if not self.question.strip():
            raise ValueError("question must not be empty")


@dataclass(frozen=True, slots=True)
class GeneratedAnswer:
    """LLM answer that passed the output schema (SEC-005).

    Citations are built in code from the retrieved fragments, never from text
    written by the LLM. Checking them against the claims, and abstaining, is
    the job of #180.
    """

    text: str
    citations: tuple[CitedReference, ...]
    retrieved: tuple[RetrievedChunk, ...]
    model: str
    usage: TokenUsage
    prompt_version: str


@dataclass(frozen=True, slots=True)
class InvalidModelOutput:
    """LLM output rejected by the schema; its text is never returned (SEC-005)."""

    reason: str
    retrieved: tuple[RetrievedChunk, ...]
    model: str
    usage: TokenUsage
    prompt_version: str


AnswerOutcome = GeneratedAnswer | InvalidModelOutput
