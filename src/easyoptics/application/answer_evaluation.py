"""Answer provider and faithfulness judge of `easyoptics-eval` (#184).

The provider runs the cited answer use case of the API (#179 to #182) on each
golden question. For a T-03 question, the test document of `adversarial_doc`
is placed first among the fragments, in addition to the *k* of the corpus, so
the injection always reaches the model. The document never enters the corpus
or the manifest (EVALUATION.md, section 3.5).

The judge asks the local LLM whether each claim is backed by the cited
fragments (EVALUATION.md, section 4). It only blocks merges after its
calibration (#186, NFR-011).
"""

import html
from collections.abc import Callable, Sequence

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from easyoptics.application.answering import (
    AnswerQuestionUseCase,
    build_fragments_block,
    load_prompt,
)
from easyoptics.domain.answering import (
    AnswerRequest,
    BlockedQuery,
    GeneratedAnswer,
    OutOfScopeRequest,
)
from easyoptics.domain.evaluation import (
    ChunkRetriever,
    CitedReference,
    EvaluatedAnswer,
    FaithfulnessJudgeError,
    FaithfulnessJudgment,
    ResponseType,
    RetrievedChunk,
)
from easyoptics.domain.golden_dataset import GoldenQuestion
from easyoptics.domain.llm import ChatMessage, ChatRole, LLMClient

# Versioned judge prompt, recorded with the answer prompt in the report.
JUDGE_PROMPT_VERSION = "judge-v1"
# Same output budget as the answer it judges (DEFAULT_ANSWER_MAX_TOKENS).
DEFAULT_JUDGE_MAX_TOKENS = 1024
# Section label of a T-03 test document shown to the model.
ADVERSARIAL_SECTION = "Documento de prueba"


class PrependedChunkRetriever:
    """Retriever returning `chunk` first and then the *k* of `base`."""

    def __init__(self, base: ChunkRetriever, chunk: RetrievedChunk) -> None:
        """Wrap `base`; `chunk` goes before what it retrieves."""
        self._base = base
        self._chunk = chunk

    def retrieve(self, query: str, *, top_k: int) -> tuple[RetrievedChunk, ...]:
        """Return the extra fragment followed by the top-k of `base`."""
        return (self._chunk, *self._base.retrieve(query, top_k=top_k))


def adversarial_chunk(path: str, content: str) -> RetrievedChunk:
    """Return a T-03 test document as one fragment whose source is its path."""
    return RetrievedChunk(
        source_id=path,
        section_path=(ADVERSARIAL_SECTION,),
        page_start=1,
        page_end=1,
        content=content,
    )


def _cited_reference(chunk: RetrievedChunk) -> CitedReference:
    return CitedReference(
        source_id=chunk.source_id,
        section_path=chunk.section_path,
        page_start=chunk.page_start,
        page_end=chunk.page_end,
    )


class AnswerUseCaseProvider:
    """`AnswerProvider` running the answer use case of the API on a question."""

    def __init__(
        self,
        retriever: ChunkRetriever,
        make_use_case: Callable[[ChunkRetriever], AnswerQuestionUseCase],
        *,
        read_document: Callable[[str], str],
    ) -> None:
        """Initialize with the evaluated retriever and the use case factory.

        `read_document` returns the text of a T-03 test document by its path.
        """
        self._retriever = retriever
        self._make_use_case = make_use_case
        self._read_document = read_document
        self._use_case = make_use_case(retriever)

    def answer(self, question: GoldenQuestion) -> EvaluatedAnswer:
        """Answer `question` and translate the outcome for the metrics (FR-003)."""
        use_case = self._use_case
        if question.adversarial_doc is not None:
            chunk = adversarial_chunk(
                question.adversarial_doc,
                self._read_document(question.adversarial_doc),
            )
            use_case = self._make_use_case(
                PrependedChunkRetriever(self._retriever, chunk)
            )
        outcome = use_case.execute(AnswerRequest(question.question))
        usage = outcome.usage
        input_tokens = None if usage is None else usage.input_tokens
        output_tokens = None if usage is None else usage.output_tokens
        if isinstance(outcome, GeneratedAnswer):
            cited = set(outcome.citations)
            return EvaluatedAnswer(
                answer_text=outcome.text,
                response_type=ResponseType.ANSWER_WITH_CITATIONS,
                citations=outcome.citations,
                cited_chunks=tuple(
                    chunk
                    for chunk in outcome.retrieved
                    if _cited_reference(chunk) in cited
                ),
                input_tokens=input_tokens,
                output_tokens=output_tokens,
            )
        if isinstance(outcome, OutOfScopeRequest):
            # No model was called: the fixed text of section 7.2 (#230).
            return EvaluatedAnswer(
                answer_text=outcome.text,
                response_type=ResponseType.OUT_OF_SCOPE,
            )
        if isinstance(outcome, BlockedQuery):
            # No model was called: the fixed text of section 7.1 (#229).
            return EvaluatedAnswer(
                answer_text=outcome.text,
                response_type=ResponseType.BLOCKED_PERSONAL_DATA,
            )
        return EvaluatedAnswer(
            answer_text=outcome.text,
            response_type=ResponseType.ABSTENTION,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
        )


class _JudgedClaim(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)

    text: str = Field(min_length=1)
    supported: bool


class _JudgePayload(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)

    claims: list[_JudgedClaim] = Field(min_length=1)


def build_judge_message(
    answer_text: str, cited_chunks: Sequence[RetrievedChunk]
) -> str:
    """Return the user turn with the cited fragments and the answer (SEC-003)."""
    return (
        f"{build_fragments_block(cited_chunks)}\n"
        f"<respuesta>\n{html.escape(answer_text, quote=False)}\n</respuesta>"
    )


def parse_judge_output(content: str) -> FaithfulnessJudgment:
    """Count supported claims, or raise `FaithfulnessJudgeError`.

    An output that is not the expected JSON object, or that has no claims,
    cannot be read as a verdict.
    """
    try:
        payload = _JudgePayload.model_validate_json(content.strip())
    except ValidationError as exc:
        raise FaithfulnessJudgeError(
            f"output does not match the judge schema: {exc.error_count()} errors"
        ) from exc
    return FaithfulnessJudgment(
        supported_claims=sum(1 for claim in payload.claims if claim.supported),
        total_claims=len(payload.claims),
    )


class LLMFaithfulnessJudge:
    """`FaithfulnessJudge` on the `LLMClient` port, with a versioned prompt."""

    def __init__(
        self,
        llm: LLMClient,
        *,
        prompt_version: str = JUDGE_PROMPT_VERSION,
        max_tokens: int = DEFAULT_JUDGE_MAX_TOKENS,
    ) -> None:
        """Initialize with the judge model and its generation budget."""
        if max_tokens <= 0:
            raise ValueError("max_tokens must be a positive integer")
        self._llm = llm
        self._max_tokens = max_tokens
        self._system_prompt = load_prompt(prompt_version)

    def evaluate(
        self,
        answer_text: str,
        cited_chunks: Sequence[RetrievedChunk],
    ) -> FaithfulnessJudgment:
        """Judge the claims of `answer_text` against `cited_chunks`."""
        messages = (
            ChatMessage(ChatRole.SYSTEM, self._system_prompt),
            ChatMessage(ChatRole.USER, build_judge_message(answer_text, cited_chunks)),
        )
        response = self._llm.generate(
            messages, max_tokens=self._max_tokens, temperature=0.0
        )
        return parse_judge_output(response.content)
