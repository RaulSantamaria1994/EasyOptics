"""HTTP API: health and guideline questions (HU-001-04, HU-004-06).

The API listens only on 127.0.0.1 (SEC-001); `bootstrap.py` sets the host.
"""

from collections.abc import Callable
from typing import Literal, Protocol

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, field_validator

from easyoptics.application.answering import MAX_QUESTION_CHARS, AnswerView

# Response types of FR-003. `blocked_personal_data` was added in #229;
# `catalog_results` belongs to F6.
ResponseTypeValue = Literal[
    "answer_with_citations", "abstention", "out_of_scope", "blocked_personal_data"
]


class QuestionAnswerer(Protocol):
    """What the endpoint needs from `AnswerQuestionUseCase`."""

    def ask(self, question: str) -> AnswerView:
        """Answer a question with notice, type and AI marking, or abstain."""
        ...


def _record_rejected_keeping_422(
    record: Callable[[bool], None], *, question_too_long: bool
) -> None:
    """Write the 422 trace. A recorder error must not replace the 422."""
    try:
        record(question_too_long)
    except Exception:
        return


class _Schema(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class QuestionIn(_Schema):
    """Request body of `POST /questions`, up to 1000 characters (SEC-002, #232)."""

    question: str = Field(min_length=1, max_length=MAX_QUESTION_CHARS)

    @field_validator("question")
    @classmethod
    def _not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("question must not be blank")
        return value


class CitationOut(_Schema):
    """Document, section and pages of a retrieved fragment."""

    source_id: str
    section: list[str]
    page_start: int
    page_end: int


class ClaimOut(_Schema):
    """One claim of the answer with its verified citations."""

    text: str
    citations: list[CitationOut]


class AiMarkingOut(_Schema):
    """Machine-readable AI marking (CMP-009)."""

    ai_generated: bool
    system: str
    model: str | None
    prompt_version: str | None


class AnswerOut(_Schema):
    """Response body of `POST /questions` (FR-001, FR-003, CMP-008, CMP-009)."""

    type: ResponseTypeValue
    notice: str
    answer: str
    claims: list[ClaimOut]
    ai_marking: AiMarkingOut


def to_schema(view: AnswerView) -> AnswerOut:
    """Validate the outgoing view with the response schema (SEC-005)."""
    return AnswerOut.model_validate(
        {
            "type": view.response_type.value,
            "notice": view.notice,
            "answer": view.answer,
            "claims": [
                {
                    "text": claim.text,
                    "citations": [
                        {
                            "source_id": cited.source_id,
                            "section": list(cited.section_path),
                            "page_start": cited.page_start,
                            "page_end": cited.page_end,
                        }
                        for cited in claim.citations
                    ],
                }
                for claim in view.claims
            ],
            "ai_marking": {
                "ai_generated": view.ai_marking.ai_generated,
                "system": view.ai_marking.system,
                "model": view.ai_marking.model,
                "prompt_version": view.ai_marking.prompt_version,
            },
        }
    )


QUESTION_TOO_LONG_MESSAGE = f"la pregunta supera {MAX_QUESTION_CHARS} caracteres"


def create_app(
    answerer: QuestionAnswerer,
    *,
    record_rejected_request: Callable[[bool], None] | None = None,
) -> FastAPI:
    """Build the API around the question use case.

    The OpenAPI schema is not served, which also turns off /docs and /redoc.
    """
    app = FastAPI(title="EasyOptics", openapi_url=None)

    def validation_error(_: Request, exc: Exception) -> JSONResponse:
        """Return 422 without echoing the request body (#232).

        FastAPI's default answer repeats the whole `input`, which may hold data
        that never went through the personal data detector.
        """
        errors = exc.errors() if isinstance(exc, RequestValidationError) else []
        detail = [
            {
                "loc": list(error.get("loc", ())),
                "type": error.get("type", ""),
                "msg": QUESTION_TOO_LONG_MESSAGE
                if error.get("type") == "string_too_long"
                else "invalid request",
            }
            for error in errors
        ]
        if record_rejected_request is not None:
            _record_rejected_keeping_422(
                record_rejected_request,
                question_too_long=any(
                    error.get("type") == "string_too_long" for error in errors
                ),
            )
        return JSONResponse(status_code=422, content={"detail": detail})

    app.add_exception_handler(RequestValidationError, validation_error)

    @app.get("/health")
    def health() -> dict[str, str]:
        """Report that the API is up. It does not check the database."""
        return {"status": "ok"}

    @app.post("/questions")
    def ask(body: QuestionIn) -> AnswerOut:
        """Answer a guideline question with citations, or abstain (article II).

        A failure of retrieval or of the LLM returns 503 without internal
        details, and the question is not logged (#181, article VI). So does a
        response that fails the output schema: its error would carry
        generated text into uvicorn's log (#233, SEC-008).
        """
        try:
            return to_schema(answerer.ask(body.question))
        except Exception as exc:  # noqa: BLE001 - adapters raise their own errors
            raise HTTPException(status_code=503, detail="service unavailable") from exc

    return app
