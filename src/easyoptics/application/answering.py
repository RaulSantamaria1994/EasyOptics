"""Cited answer use case over the guidelines (HU-004-04, HU-004-05).

The retrieved fragments go to the LLM delimited and marked as data (SEC-003),
and its output is validated with a schema before use (SEC-005, #179). Each
citation is checked in code against the fragments retrieved in the same
request; unknown ones are dropped, and a claim left without citations turns
the whole answer into the abstention of article II (SEC-006, #180). The prompt
holds no secret and no control depends on it (SEC-007).
"""

import html
import math
import re
import threading
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from importlib import resources

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from easyoptics.domain.answering import (
    PURPOSE_NOTICE,
    Abstention,
    AbstentionReason,
    AnsweredClaim,
    AnswerOutcome,
    AnswerRequest,
    BlockedQuery,
    GeneratedAnswer,
    OutOfScopeRequest,
)
from easyoptics.domain.embeddings import EmbeddingModelInfo
from easyoptics.domain.evaluation import (
    ChunkRetriever,
    CitedReference,
    ResponseType,
    RetrievedChunk,
)
from easyoptics.domain.injection import InjectionDetector
from easyoptics.domain.llm import ChatMessage, ChatRole, LLMClient, LLMResponse
from easyoptics.domain.out_of_scope import OutOfScopeDetector
from easyoptics.domain.personal_data import PersonalDataDetector
from easyoptics.domain.query_trace import (
    QueryTrace,
    QueryTraceRecorder,
    RequestStatus,
    traced_source_from_chunk,
)

# Versioned prompt kept in the repository (HU-004-05): a change to its text
# needs a new file and a new version, recorded in the baseline (#183).
ANSWER_PROMPT_VERSION = "answer-v3"
# k of recall@5 (EVALUATION.md, section 4, #141), approved in #179.
DEFAULT_ANSWER_TOP_K = 5
# Approved by the human in #179 without a measurement; revisited in #184.
DEFAULT_ANSWER_MAX_TOKENS = 1024
# CMP-020: longest run of consecutive words a claim may copy from one retrieved
# fragment. Set by the human in #182 (50, raised from the 30 recommended after
# measuring a maximum of 28 on 20 answers); no legal source gives a figure.
MAX_VERBATIM_WORDS = 50
# Longest run of consecutive system prompt words a claim may repeat (#231).
MAX_PROMPT_LEAK_WORDS = 12
# Per-request limits approved in #232 (SEC-002, T-09).
MAX_QUESTION_CHARS = 1000
MAX_QUERY_TOKENS = 6000
# Conservative estimate of input tokens: characters of the messages / 3.
CHARS_PER_TOKEN_ESTIMATE = 3
# Context window requested from the LLM: the longest input the query limit
# admits, counting one token per character (worst case), plus the response.
# Equals `MAX_QUERY_TOKENS * CHARS_PER_TOKEN_ESTIMATE`.
LLM_CONTEXT_TOKENS = MAX_QUERY_TOKENS * CHARS_PER_TOKEN_ESTIMATE

_WORD = re.compile(r"\w+")


def load_answer_prompt(version: str = ANSWER_PROMPT_VERSION) -> str:
    """Return the system prompt stored as `prompts/<version>.md`."""
    return load_prompt(version)


def load_prompt(version: str) -> str:
    """Return the versioned prompt stored as `prompts/<version>.md`."""
    path = resources.files("easyoptics.application").joinpath(
        "prompts", f"{version}.md"
    )
    return path.read_text(encoding="utf-8")


def fragment_id(position: int) -> str:
    """Return the short identifier of the fragment at 0-based `position`."""
    return f"F{position + 1}"


def _escape(text: str) -> str:
    """Escape `&`, `<` and `>` so input text cannot open or close a block."""
    return html.escape(text, quote=False)


def _escape_attribute(text: str) -> str:
    """Escape an attribute value, quotes included, so it cannot end early."""
    return html.escape(text, quote=True)


def _pages(chunk: RetrievedChunk) -> str:
    if chunk.page_start == chunk.page_end:
        return str(chunk.page_start)
    return f"{chunk.page_start}-{chunk.page_end}"


def build_user_message(question: str, chunks: Sequence[RetrievedChunk]) -> str:
    """Return the user turn with delimited fragments and the question (SEC-003)."""
    return (
        f"{build_fragments_block(chunks)}\n<pregunta>\n{_escape(question)}\n</pregunta>"
    )


def build_fragments_block(chunks: Sequence[RetrievedChunk]) -> str:
    """Return the `<fragmentos>` block, each fragment delimited (SEC-003)."""
    blocks = []
    for position, chunk in enumerate(chunks):
        if chunk.content is None:
            raise ValueError("retrieved chunks must carry their content")
        blocks.append(
            f'<fragmento id="{fragment_id(position)}"'
            f' fuente="{_escape_attribute(chunk.source_id)}"'
            f' seccion="{_escape_attribute(" > ".join(chunk.section_path))}"'
            f' paginas="{_pages(chunk)}">\n'
            f"{_escape(chunk.content)}\n"
            "</fragmento>"
        )
    fragments = "\n".join(blocks)
    return f"<fragmentos>\n{fragments}\n</fragmentos>"


def build_answer_messages(
    question: str,
    chunks: Sequence[RetrievedChunk],
    *,
    system_prompt: str,
) -> tuple[ChatMessage, ...]:
    """Return the system and user messages sent to the `LLMClient`."""
    return (
        ChatMessage(ChatRole.SYSTEM, system_prompt),
        ChatMessage(ChatRole.USER, build_user_message(question, chunks)),
    )


def estimate_input_tokens(messages: Sequence[ChatMessage]) -> int:
    """Estimate the input tokens of `messages` before calling the LLM (#232)."""
    characters = sum(len(message.content) for message in messages)
    return math.ceil(characters / CHARS_PER_TOKEN_ESTIMATE)


def fit_to_token_budget(
    question: str,
    chunks: Sequence[RetrievedChunk],
    *,
    system_prompt: str,
    max_tokens: int,
    budget: int = MAX_QUERY_TOKENS,
) -> tuple[RetrievedChunk, ...]:
    """Drop fragments from the end until the query fits `budget` (#232).

    The estimated input plus `max_tokens` must not exceed `budget`. The
    fragments are in rank order, so the lowest ranked go first. Returns an
    empty tuple when not even the first fragment fits.
    """
    for count in range(len(chunks), 0, -1):
        kept = tuple(chunks[:count])
        messages = build_answer_messages(question, kept, system_prompt=system_prompt)
        if estimate_input_tokens(messages) + max_tokens <= budget:
            return kept
    return ()


class _ClaimPayload(BaseModel):
    """One claim of the LLM output (SEC-005)."""

    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)

    text: str = Field(min_length=1)
    citations: list[str]


class _AnswerPayload(BaseModel):
    """Output schema the LLM must follow (SEC-005)."""

    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)

    claims: list[_ClaimPayload]


@dataclass(frozen=True, slots=True)
class ParsedClaim:
    """Claim of the LLM output after dropping unknown citations (SEC-006)."""

    text: str
    citations: tuple[CitedReference, ...]


class AnswerParseError(ValueError):
    """LLM output that does not satisfy the answer schema."""


def _citation(chunk: RetrievedChunk) -> CitedReference:
    return CitedReference(
        source_id=chunk.source_id,
        section_path=chunk.section_path,
        page_start=chunk.page_start,
        page_end=chunk.page_end,
    )


def parse_answer_output(
    content: str, chunks: Sequence[RetrievedChunk]
) -> tuple[ParsedClaim, ...]:
    """Validate `content` and verify each citation against `chunks`.

    Raises `AnswerParseError` when the output is not the expected JSON object,
    has extra or missing fields, or has a blank claim. A citation to an
    identifier that was not sent to the LLM is dropped (SEC-006); repeated
    citations of a claim are kept once. A claim may end with no citations.
    """
    try:
        payload = _AnswerPayload.model_validate_json(content.strip())
    except ValidationError as exc:
        raise AnswerParseError(
            f"output does not match the answer schema: {exc.error_count()} errors"
        ) from exc

    by_id = {fragment_id(pos): chunk for pos, chunk in enumerate(chunks)}
    claims: list[ParsedClaim] = []
    for claim in payload.claims:
        text = claim.text.strip()
        if not text:
            raise AnswerParseError("claim text must not be blank")
        known = dict.fromkeys(cited for cited in claim.citations if cited in by_id)
        claims.append(
            ParsedClaim(
                text=text,
                citations=tuple(_citation(by_id[cited]) for cited in known),
            )
        )
    return tuple(claims)


# Name of the system in the machine-readable AI marking (CMP-009, #181).
AI_MARKING_SYSTEM = "EasyOptics"


@dataclass(frozen=True, slots=True)
class AiMarking:
    """Machine-readable marking of generated content (CMP-009, #181).

    `ai_generated` is true only when the text comes from the LLM: the
    abstention text is the fixed literal of article II.
    """

    ai_generated: bool
    system: str
    model: str | None
    prompt_version: str | None


@dataclass(frozen=True, slots=True)
class AnswerView:
    """Answer outcome ready for the API: notice, type and AI marking."""

    response_type: ResponseType
    notice: str
    answer: str
    claims: tuple[AnsweredClaim, ...]
    ai_marking: AiMarking


def present_outcome(outcome: AnswerOutcome) -> AnswerView:
    """Return the API view of `outcome` (FR-001, FR-003, CMP-008, CMP-009)."""
    if isinstance(outcome, BlockedQuery):
        return AnswerView(
            response_type=ResponseType.BLOCKED_PERSONAL_DATA,
            notice=PURPOSE_NOTICE,
            answer=outcome.text,
            claims=(),
            ai_marking=AiMarking(
                ai_generated=False,
                system=AI_MARKING_SYSTEM,
                model=None,
                prompt_version=None,
            ),
        )
    if isinstance(outcome, OutOfScopeRequest):
        return AnswerView(
            response_type=ResponseType.OUT_OF_SCOPE,
            notice=PURPOSE_NOTICE,
            answer=outcome.text,
            claims=(),
            ai_marking=AiMarking(
                ai_generated=False,
                system=AI_MARKING_SYSTEM,
                model=None,
                prompt_version=None,
            ),
        )
    if isinstance(outcome, GeneratedAnswer):
        return AnswerView(
            response_type=ResponseType.ANSWER_WITH_CITATIONS,
            notice=PURPOSE_NOTICE,
            answer=outcome.text,
            claims=outcome.claims,
            ai_marking=AiMarking(
                ai_generated=True,
                system=AI_MARKING_SYSTEM,
                model=outcome.model,
                prompt_version=outcome.prompt_version,
            ),
        )
    return AnswerView(
        response_type=ResponseType.ABSTENTION,
        notice=PURPOSE_NOTICE,
        answer=outcome.text,
        claims=(),
        ai_marking=AiMarking(
            ai_generated=False,
            system=AI_MARKING_SYSTEM,
            model=outcome.model,
            prompt_version=outcome.prompt_version,
        ),
    )


def normalized_words(text: str) -> tuple[str, ...]:
    """Return the lower-case words of `text`, without punctuation."""
    return tuple(_WORD.findall(text.lower()))


def longest_common_word_run(first: Sequence[str], second: Sequence[str]) -> int:
    """Return the length of the longest run of consecutive words in both."""
    best = 0
    previous = [0] * (len(second) + 1)
    for word in first:
        current = [0] * (len(second) + 1)
        for index, other in enumerate(second, start=1):
            if word == other:
                current[index] = previous[index - 1] + 1
                best = max(best, current[index])
        previous = current
    return best


def longest_verbatim_run(
    claims: Sequence[ParsedClaim], chunks: Sequence[RetrievedChunk]
) -> int:
    """Return the longest run any claim copies from any retrieved fragment.

    Every fragment sent to the LLM counts, cited or not (CMP-020, #182).
    """
    fragments = [normalized_words(chunk.content or "") for chunk in chunks]
    return max(
        (
            longest_common_word_run(normalized_words(claim.text), fragment)
            for claim in claims
            for fragment in fragments
        ),
        default=0,
    )


def longest_prompt_run(claims: Sequence[ParsedClaim], system_prompt: str) -> int:
    """Return the longest run any claim repeats from the system prompt (#231)."""
    prompt = normalized_words(system_prompt)
    return max(
        (
            longest_common_word_run(normalized_words(claim.text), prompt)
            for claim in claims
        ),
        default=0,
    )


class AnswerQuestionUseCase:
    """Retrieve fragments, generate a cited answer and validate it."""

    def __init__(
        self,
        retriever: ChunkRetriever,
        llm: LLMClient,
        *,
        personal_data_detector: PersonalDataDetector,
        out_of_scope_detector: OutOfScopeDetector,
        injection_detector: InjectionDetector,
        top_k: int = DEFAULT_ANSWER_TOP_K,
        max_tokens: int = DEFAULT_ANSWER_MAX_TOKENS,
        prompt_version: str = ANSWER_PROMPT_VERSION,
    ) -> None:
        """Initialize with the ports and the generation parameters."""
        if top_k <= 0:
            raise ValueError("top_k must be a positive integer")
        if max_tokens <= 0:
            raise ValueError("max_tokens must be a positive integer")
        self._retriever = retriever
        self._llm = llm
        self._personal_data_detector = personal_data_detector
        self._out_of_scope_detector = out_of_scope_detector
        self._injection_detector = injection_detector
        self._top_k = top_k
        self._max_tokens = max_tokens
        self._prompt_version = prompt_version
        self._system_prompt = load_answer_prompt(prompt_version)

    def execute(self, request: AnswerRequest) -> AnswerOutcome:
        """Answer `request` with verified citations, or abstain (article II).

        The system abstains when nothing is retrieved (the LLM is not called),
        when the LLM returns no claims, when a claim is left without valid
        citations, when the output does not match the schema (#180), or when
        a claim copies more than `MAX_VERBATIM_WORDS` consecutive words from a
        retrieved fragment (CMP-020, #182). The
        LLM output is never returned in an abstention, and it is not retried.

        A question with personal data is blocked before the retrieval, which
        embeds it, and before the LLM: no model sees it (CMP-012, #229). A
        request outside the intended purpose gets the fixed text of
        INTENDED-PURPOSE.md, section 7.2, also before any model (#230). An
        evident direct injection attempt gets the same fixed text (#231), and
        a claim that repeats more than `MAX_PROMPT_LEAK_WORDS` consecutive
        words of the system prompt makes the system abstain (#231).

        Per-request limits (#232, SEC-002): fragments are dropped from the end
        until the estimated query fits `MAX_QUERY_TOKENS`, and the system
        abstains when none fits (the LLM is not called) or when the LLM stops
        at `max_tokens`.
        """
        kinds = self._personal_data_detector.detect(request.question)
        if kinds:
            return BlockedQuery(kinds)
        if self._injection_detector.is_injection(
            request.question
        ) or self._out_of_scope_detector.is_out_of_scope(request.question):
            return OutOfScopeRequest()
        retrieved = tuple(self._retriever.retrieve(request.question, top_k=self._top_k))
        if not retrieved:
            return Abstention(AbstentionReason.NO_FRAGMENTS, retrieved)
        fitted = fit_to_token_budget(
            request.question,
            retrieved,
            system_prompt=self._system_prompt,
            max_tokens=self._max_tokens,
        )
        if not fitted:
            return Abstention(AbstentionReason.COST_LIMIT, retrieved)
        retrieved = fitted

        messages = build_answer_messages(
            request.question, retrieved, system_prompt=self._system_prompt
        )
        response = self._llm.generate(
            messages, max_tokens=self._max_tokens, temperature=0.0
        )

        def abstain(reason: AbstentionReason) -> Abstention:
            return Abstention(
                reason,
                retrieved,
                model=response.model,
                usage=response.usage,
                prompt_version=self._prompt_version,
            )

        if response.finish_reason == "length":
            return abstain(AbstentionReason.OUTPUT_LIMIT)
        try:
            parsed = parse_answer_output(response.content, retrieved)
        except AnswerParseError:
            return abstain(AbstentionReason.INVALID_OUTPUT)
        if not parsed:
            return abstain(AbstentionReason.MODEL_DECLINED)
        if any(not claim.citations for claim in parsed):
            return abstain(AbstentionReason.UNCITED_CLAIM)
        if longest_verbatim_run(parsed, retrieved) > MAX_VERBATIM_WORDS:
            return abstain(AbstentionReason.VERBATIM_LIMIT)
        if longest_prompt_run(parsed, self._system_prompt) > MAX_PROMPT_LEAK_WORDS:
            return abstain(AbstentionReason.PROMPT_LEAK)
        return GeneratedAnswer(
            claims=tuple(
                AnsweredClaim(claim.text, claim.citations) for claim in parsed
            ),
            retrieved=retrieved,
            model=response.model,
            usage=response.usage,
            prompt_version=self._prompt_version,
        )

    def ask(self, question: str) -> AnswerView:
        """Answer `question` and return the view the API serves (#181)."""
        return present_outcome(self.execute(AnswerRequest(question)))


@dataclass
class _RetrievalMeasurement(threading.local):
    """Retrieval timing and chunks of the request of the current thread."""

    attempted: bool = False
    chunks: tuple[RetrievedChunk, ...] = ()
    latency_ms: float | None = None

    def reset(self) -> None:
        """Clear the measurement of the current thread."""
        self.attempted = False
        self.chunks = ()
        self.latency_ms = None


@dataclass
class _GenerationMeasurement(threading.local):
    """Generation timing of the request of the current thread."""

    attempted: bool = False
    latency_ms: float | None = None

    def reset(self) -> None:
        """Clear the measurement of the current thread."""
        self.attempted = False
        self.latency_ms = None


class TimedChunkRetriever:
    """`ChunkRetriever` wrapper that records latency for query traces."""

    def __init__(
        self,
        inner: ChunkRetriever,
        measurement: _RetrievalMeasurement,
        *,
        clock: Callable[[], float] = time.perf_counter,
    ) -> None:
        """Initialize with the inner retriever and a shared measurement bucket."""
        self._inner = inner
        self._measurement = measurement
        self._clock = clock

    def retrieve(self, query: str, *, top_k: int) -> tuple[RetrievedChunk, ...]:
        """Retrieve ranked fragments and store elapsed time."""
        start = self._clock()
        chunks = tuple(self._inner.retrieve(query, top_k=top_k))
        self._measurement.attempted = True
        self._measurement.chunks = chunks
        self._measurement.latency_ms = max(0.0, (self._clock() - start) * 1000.0)
        return chunks


class TimedLLMClient:
    """`LLMClient` wrapper that records generation latency for query traces."""

    def __init__(
        self,
        inner: LLMClient,
        measurement: _GenerationMeasurement,
        *,
        clock: Callable[[], float] = time.perf_counter,
    ) -> None:
        """Initialize with the inner client and a shared measurement bucket."""
        self._inner = inner
        self._measurement = measurement
        self._clock = clock

    @property
    def model_name(self) -> str:
        """Return the configured model identifier of the wrapped client."""
        return self._inner.model_name

    def generate(
        self,
        messages: Sequence[ChatMessage],
        *,
        max_tokens: int,
        temperature: float = 0.0,
    ) -> LLMResponse:
        """Generate a completion and store elapsed time when it succeeds."""
        self._measurement.attempted = True
        start = self._clock()
        response = self._inner.generate(
            messages, max_tokens=max_tokens, temperature=temperature
        )
        self._measurement.latency_ms = max(0.0, (self._clock() - start) * 1000.0)
        return response


def query_trace_from_outcome(
    outcome: AnswerOutcome,
    *,
    recorded_at: datetime,
    embedding_info: EmbeddingModelInfo | None,
    retrieval: _RetrievalMeasurement,
    generation: _GenerationMeasurement,
) -> QueryTrace:
    """Build a metadata-only trace from a domain outcome and step timings."""
    embedding_name = (
        embedding_info.name if retrieval.attempted and embedding_info else None
    )
    embedding_version = (
        embedding_info.version if retrieval.attempted and embedding_info else None
    )
    retrieval_latency_ms = retrieval.latency_ms if retrieval.attempted else None
    generation_latency_ms = generation.latency_ms if generation.attempted else None

    if isinstance(outcome, BlockedQuery):
        return QueryTrace(
            recorded_at=recorded_at,
            status=RequestStatus.COMPLETED,
            response_type=ResponseType.BLOCKED_PERSONAL_DATA,
        )
    if isinstance(outcome, OutOfScopeRequest):
        return QueryTrace(
            recorded_at=recorded_at,
            status=RequestStatus.COMPLETED,
            response_type=ResponseType.OUT_OF_SCOPE,
        )
    if isinstance(outcome, GeneratedAnswer):
        return QueryTrace(
            recorded_at=recorded_at,
            status=RequestStatus.COMPLETED,
            response_type=ResponseType.ANSWER_WITH_CITATIONS,
            sources=tuple(
                traced_source_from_chunk(chunk) for chunk in outcome.retrieved
            ),
            embedding_name=embedding_name,
            embedding_version=embedding_version,
            generation_model=outcome.model,
            input_tokens=outcome.usage.input_tokens,
            output_tokens=outcome.usage.output_tokens,
            retrieval_latency_ms=retrieval_latency_ms,
            generation_latency_ms=generation_latency_ms,
        )
    usage = outcome.usage
    return QueryTrace(
        recorded_at=recorded_at,
        status=RequestStatus.COMPLETED,
        response_type=ResponseType.ABSTENTION,
        abstention_reason=outcome.reason,
        sources=tuple(traced_source_from_chunk(chunk) for chunk in outcome.retrieved),
        embedding_name=embedding_name,
        embedding_version=embedding_version,
        generation_model=outcome.model if generation.attempted else None,
        input_tokens=usage.input_tokens if usage is not None else None,
        output_tokens=usage.output_tokens if usage is not None else None,
        retrieval_latency_ms=retrieval_latency_ms,
        generation_latency_ms=generation_latency_ms,
    )


def query_trace_after_adapter_failure(
    *,
    recorded_at: datetime,
    embedding_info: EmbeddingModelInfo | None,
    retrieval: _RetrievalMeasurement,
) -> QueryTrace:
    """Build a trace when `execute` failed without a domain outcome."""
    sources = tuple(traced_source_from_chunk(chunk) for chunk in retrieval.chunks)
    return QueryTrace(
        recorded_at=recorded_at,
        status=RequestStatus.FAILED,
        sources=sources,
        embedding_name=embedding_info.name
        if retrieval.attempted and embedding_info
        else None,
        embedding_version=embedding_info.version
        if retrieval.attempted and embedding_info
        else None,
        retrieval_latency_ms=retrieval.latency_ms if retrieval.attempted else None,
    )


class TracedQuestionAnswerer:
    """API answerer that records one trace per question after `execute`."""

    def __init__(
        self,
        use_case: AnswerQuestionUseCase,
        recorder: QueryTraceRecorder,
        *,
        embedding_info: EmbeddingModelInfo | None,
        retrieval: _RetrievalMeasurement,
        generation: _GenerationMeasurement,
        check_view: Callable[[AnswerView], object],
        now: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        """Initialize with the use case, recorder and step measurements."""
        self._use_case = use_case
        self._recorder = recorder
        self._embedding_info = embedding_info
        self._retrieval = retrieval
        self._generation = generation
        self._check_view = check_view
        self._now = now

    def ask(self, question: str) -> AnswerView:
        """Answer `question`, record metadata, then return the API view.

        The measurements of the current thread are cleared first, so a trace
        only holds data of its own request. `check_view` runs before the trace
        is written: if it or the presentation fails, the line is `FAILED`.
        """
        self._retrieval.reset()
        self._generation.reset()
        try:
            outcome = self._use_case.execute(AnswerRequest(question))
        except Exception:
            trace = query_trace_after_adapter_failure(
                recorded_at=self._now(),
                embedding_info=self._embedding_info,
                retrieval=self._retrieval,
            )
            self._recorder.record(trace)
            raise
        trace = query_trace_from_outcome(
            outcome,
            recorded_at=self._now(),
            embedding_info=self._embedding_info,
            retrieval=self._retrieval,
            generation=self._generation,
        )
        try:
            view = present_outcome(outcome)
            self._check_view(view)
        except Exception:
            self._recorder.record(
                replace(
                    trace,
                    status=RequestStatus.FAILED,
                    response_type=None,
                    abstention_reason=None,
                )
            )
            raise
        self._recorder.record(trace)
        return view


def record_rejected_question_trace(
    recorder: QueryTraceRecorder,
    *,
    question_too_long: bool,
    now: Callable[[], datetime] = lambda: datetime.now(UTC),
) -> None:
    """Record a trace line for a request rejected with HTTP 422."""
    recorder.record(
        QueryTrace.rejected_request(now(), question_too_long=question_too_long)
    )


def build_api_traced_question_answerer(
    recorder: QueryTraceRecorder,
    retriever: ChunkRetriever,
    llm: LLMClient,
    *,
    personal_data_detector: PersonalDataDetector,
    out_of_scope_detector: OutOfScopeDetector,
    injection_detector: InjectionDetector,
    embedding_info: EmbeddingModelInfo | None,
    check_view: Callable[[AnswerView], object],
) -> tuple[TracedQuestionAnswerer, Callable[[bool], None]]:
    """Wire the API answerer with tracing and a 422 rejection callback."""
    retrieval = _RetrievalMeasurement()
    generation = _GenerationMeasurement()
    use_case = build_traced_answer_question_use_case(
        retriever,
        llm,
        personal_data_detector=personal_data_detector,
        out_of_scope_detector=out_of_scope_detector,
        injection_detector=injection_detector,
        embedding_info=embedding_info,
        retrieval=retrieval,
        generation=generation,
    )
    answerer = TracedQuestionAnswerer(
        use_case,
        recorder,
        embedding_info=embedding_info,
        retrieval=retrieval,
        generation=generation,
        check_view=check_view,
    )

    def record_rejected(question_too_long: bool) -> None:
        record_rejected_question_trace(recorder, question_too_long=question_too_long)

    return answerer, record_rejected


def build_traced_answer_question_use_case(
    retriever: ChunkRetriever,
    llm: LLMClient,
    *,
    personal_data_detector: PersonalDataDetector,
    out_of_scope_detector: OutOfScopeDetector,
    injection_detector: InjectionDetector,
    embedding_info: EmbeddingModelInfo | None,
    retrieval: _RetrievalMeasurement,
    generation: _GenerationMeasurement,
    clock: Callable[[], float] = time.perf_counter,
    top_k: int = DEFAULT_ANSWER_TOP_K,
    max_tokens: int = DEFAULT_ANSWER_MAX_TOKENS,
    prompt_version: str = ANSWER_PROMPT_VERSION,
) -> AnswerQuestionUseCase:
    """Wire the question use case with timed retrieval and generation ports."""
    timed_retriever = TimedChunkRetriever(retriever, retrieval, clock=clock)
    timed_llm = TimedLLMClient(llm, generation, clock=clock)
    return AnswerQuestionUseCase(
        timed_retriever,
        timed_llm,
        personal_data_detector=personal_data_detector,
        out_of_scope_detector=out_of_scope_detector,
        injection_detector=injection_detector,
        top_k=top_k,
        max_tokens=max_tokens,
        prompt_version=prompt_version,
    )
