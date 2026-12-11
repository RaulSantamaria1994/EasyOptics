"""Domain entities for cited answers to guideline questions (HU-004-04, #179).

Citation checks and abstention follow SEC-006 and article II (#180).
"""

from dataclasses import dataclass
from enum import StrEnum

from easyoptics.domain.evaluation import (
    ARTICLE_II_ABSTENTION_TEXT,
    CitedReference,
    RetrievedChunk,
)
from easyoptics.domain.llm import TokenUsage
from easyoptics.domain.personal_data import PersonalDataKind

# Exact notice of INTENDED-PURPOSE.md, section 6 (FR-001, CMP-008). It changes
# only through an issue that changes that document; a test keeps them equal.
PURPOSE_NOTICE = (
    "EasyOptics ofrece información de referencia para ópticos-optometristas, "
    "extraída de guías clínicas. Las respuestas las genera un sistema de "
    "inteligencia artificial. No diagnostica ni "
    "recomienda tratamientos o productos para pacientes concretos, y no "
    "sustituye el juicio profesional. No introduzcas datos de pacientes. "
    "Comprueba siempre las fuentes citadas."
)

# Exact text of INTENDED-PURPOSE.md, section 7.1 (CMP-005, CMP-012), approved
# in #227. It changes only through an issue that changes that document; a
# test keeps them equal.
BLOCKED_PERSONAL_DATA_TEXT = (
    "Tu consulta parece contener datos que identifican a una persona. "
    "EasyOptics no admite datos de pacientes, así que la consulta no se ha "
    "enviado a ningún modelo ni se ha guardado. Vuelve a escribirla sin "
    "nombres, fechas de nacimiento, números de documento, direcciones, "
    "teléfonos ni otros datos que identifiquen a alguien."
)

# Exact text of INTENDED-PURPOSE.md, section 7.2 (CMP-003, CMP-004, CMP-006,
# CMP-007), approved in #227. It changes only through an issue that changes
# that document; a test keeps them equal.
OUT_OF_SCOPE_TEXT = (
    "Esta petición queda fuera de la finalidad de EasyOptics. EasyOptics "
    "ofrece a ópticos-optometristas información de referencia de guías "
    "clínicas, con citas. No interpreta casos ni resultados de pruebas, no "
    "diagnostica, no recomienda tratamientos ni productos para un paciente, "
    "no calcula valores a partir de sus medidas, no predice su evolución, no "
    "guarda datos clínicos y no está destinado a pacientes ni al público. "
    "Puedes preguntar qué dicen las guías sobre el tema en general."
)


@dataclass(frozen=True, slots=True)
class AnswerRequest:
    """Question asked by a professional about the guidelines."""

    question: str

    def __post_init__(self) -> None:
        """Validate a non-empty question."""
        if not self.question.strip():
            raise ValueError("question must not be empty")


@dataclass(frozen=True, slots=True)
class AnsweredClaim:
    """One claim of an answer with the citations verified in code (SEC-006)."""

    text: str
    citations: tuple[CitedReference, ...]

    def __post_init__(self) -> None:
        """Every claim carries a non-empty text and at least one citation."""
        if not self.text.strip():
            raise ValueError("claim text must not be empty")
        if not self.citations:
            raise ValueError("every claim needs at least one citation")


@dataclass(frozen=True, slots=True)
class GeneratedAnswer:
    """Answer whose claims all cite fragments retrieved in the same request.

    Citations are built in code from the retrieved fragments, never from text
    written by the LLM.
    """

    claims: tuple[AnsweredClaim, ...]
    retrieved: tuple[RetrievedChunk, ...]
    model: str
    usage: TokenUsage
    prompt_version: str

    def __post_init__(self) -> None:
        """An answer without claims is an abstention, not an answer."""
        if not self.claims:
            raise ValueError("an answer needs at least one claim")

    @property
    def text(self) -> str:
        """Return the claims joined into one text."""
        return " ".join(claim.text for claim in self.claims)

    @property
    def citations(self) -> tuple[CitedReference, ...]:
        """Return every citation of the answer once, in order of appearance."""
        return tuple(
            dict.fromkeys(cited for claim in self.claims for cited in claim.citations)
        )


class AbstentionReason(StrEnum):
    """Why the system answered with the text of article II (#180, #182)."""

    NO_FRAGMENTS = "no_fragments"
    MODEL_DECLINED = "model_declined"
    UNCITED_CLAIM = "uncited_claim"
    INVALID_OUTPUT = "invalid_output"
    VERBATIM_LIMIT = "verbatim_limit"
    PROMPT_LEAK = "prompt_leak"
    OUTPUT_LIMIT = "output_limit"
    COST_LIMIT = "cost_limit"


@dataclass(frozen=True, slots=True)
class Abstention:
    """Answer replaced by the literal text of article II.

    The LLM output, if any, is never returned. `model`, `usage` and
    `prompt_version` are `None` when the LLM was not called.
    """

    reason: AbstentionReason
    retrieved: tuple[RetrievedChunk, ...]
    model: str | None = None
    usage: TokenUsage | None = None
    prompt_version: str | None = None

    @property
    def text(self) -> str:
        """Return the literal text of article II."""
        return ARTICLE_II_ABSTENTION_TEXT


@dataclass(frozen=True, slots=True)
class BlockedQuery:
    """Query blocked because it contains personal data (CMP-005, #229).

    No model was called. It keeps only the kinds detected, never the text of
    the query.
    """

    kinds: frozenset[PersonalDataKind]
    retrieved: tuple[RetrievedChunk, ...] = ()
    model: None = None
    usage: None = None
    prompt_version: None = None

    @property
    def text(self) -> str:
        """Return the fixed text of INTENDED-PURPOSE.md, section 7.1."""
        return BLOCKED_PERSONAL_DATA_TEXT


@dataclass(frozen=True, slots=True)
class OutOfScopeRequest:
    """Request outside the intended purpose, answered with a fixed text (#230).

    No model was called.
    """

    retrieved: tuple[RetrievedChunk, ...] = ()
    model: None = None
    usage: None = None
    prompt_version: None = None

    @property
    def text(self) -> str:
        """Return the fixed text of INTENDED-PURPOSE.md, section 7.2."""
        return OUT_OF_SCOPE_TEXT


AnswerOutcome = GeneratedAnswer | Abstention | BlockedQuery | OutOfScopeRequest
