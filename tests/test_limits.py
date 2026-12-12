"""Per-request limits: question size, generated tokens and query cost (#232).

Values approved in #232 (SEC-002, T-09): 1000 characters per question,
1024 generated tokens and 6000 tokens per query, input and output together.
"""

import json

from fakes import (
    FakeChunkRetriever,
    FakeInjectionDetector,
    FakeLLMClient,
    FakeOutOfScopeDetector,
    FakePersonalDataDetector,
)
from fastapi.testclient import TestClient

from easyoptics.application.answering import (
    CHARS_PER_TOKEN_ESTIMATE,
    DEFAULT_ANSWER_MAX_TOKENS,
    LLM_CONTEXT_TOKENS,
    MAX_QUERY_TOKENS,
    MAX_QUESTION_CHARS,
    AnswerQuestionUseCase,
    build_answer_messages,
    estimate_input_tokens,
    fit_to_token_budget,
    load_answer_prompt,
)
from easyoptics.domain.answering import (
    Abstention,
    AbstentionReason,
    AnswerRequest,
    GeneratedAnswer,
)
from easyoptics.domain.evaluation import RetrievedChunk
from easyoptics.domain.llm import ChatMessage, ChatRole
from easyoptics.presentation.api import QUESTION_TOO_LONG_MESSAGE, create_app

ANSWER = json.dumps({"claims": [{"text": "La guía dice X.", "citations": ["F1"]}]})
PROMPT = load_answer_prompt()


def chunk(number: int, content: str = "Texto del fragmento.") -> RetrievedChunk:
    return RetrievedChunk(
        source_id=f"guia-{number}",
        section_path=("Capítulo 1",),
        page_start=3,
        page_end=3,
        content=content,
    )


def make_use_case(
    chunks: list[RetrievedChunk], llm: FakeLLMClient
) -> AnswerQuestionUseCase:
    return AnswerQuestionUseCase(
        FakeChunkRetriever(chunks),
        llm,
        personal_data_detector=FakePersonalDataDetector(),
        out_of_scope_detector=FakeOutOfScopeDetector(),
        injection_detector=FakeInjectionDetector(),
    )


def test_approved_values() -> None:
    assert MAX_QUESTION_CHARS == 1000
    assert DEFAULT_ANSWER_MAX_TOKENS == 1024
    assert MAX_QUERY_TOKENS == 6000
    assert CHARS_PER_TOKEN_ESTIMATE == 3


# Limit 1: question size.


def client() -> TestClient:
    return TestClient(
        create_app(make_use_case([chunk(1)], FakeLLMClient(responses=[ANSWER])))
    )


def test_question_at_the_limit_is_accepted() -> None:
    response = client().post("/questions", json={"question": "a" * MAX_QUESTION_CHARS})

    assert response.status_code == 200


def test_question_over_the_limit_gets_422_without_echoing_it() -> None:
    question = "Z" * (MAX_QUESTION_CHARS + 1)

    response = client().post("/questions", json={"question": question})

    assert response.status_code == 422
    assert response.json()["detail"][0]["msg"] == QUESTION_TOO_LONG_MESSAGE
    assert "ZZZ" not in response.text


def test_other_validation_errors_do_not_echo_the_body() -> None:
    response = client().post("/questions", json={"question": "  ", "extra": "SECRETO"})

    assert response.status_code == 422
    assert "SECRETO" not in response.text


# Limit 2: generated tokens.


def test_output_cut_at_max_tokens_is_an_abstention() -> None:
    long_answer = json.dumps(
        {"claims": [{"text": "palabra " * 2000, "citations": ["F1"]}]}
    )
    llm = FakeLLMClient(responses=[long_answer])

    outcome = make_use_case([chunk(1)], llm).execute(AnswerRequest("¿X?"))

    assert isinstance(outcome, Abstention)
    assert outcome.reason is AbstentionReason.OUTPUT_LIMIT
    assert llm.calls[0][1] == DEFAULT_ANSWER_MAX_TOKENS


# Limit 3: query cost.


def test_input_estimate_is_characters_divided_by_three() -> None:
    messages = (
        ChatMessage(ChatRole.SYSTEM, "a" * 6),
        ChatMessage(ChatRole.USER, "b" * 4),
    )

    assert estimate_input_tokens(messages) == 4


def test_context_window_covers_the_largest_query() -> None:
    """The longest input the limit admits, at one token per character, fits."""
    max_chars = (MAX_QUERY_TOKENS - DEFAULT_ANSWER_MAX_TOKENS) * (
        CHARS_PER_TOKEN_ESTIMATE
    )
    base = build_answer_messages("¿X?", [chunk(1, "")], system_prompt=PROMPT)
    overhead = sum(len(message.content) for message in base)
    largest = [chunk(1, "x" * (max_chars - overhead))]

    kept = fit_to_token_budget(
        "¿X?", largest, system_prompt=PROMPT, max_tokens=DEFAULT_ANSWER_MAX_TOKENS
    )
    over = fit_to_token_budget(
        "¿X?",
        [chunk(1, "x" * (max_chars - overhead + 1))],
        system_prompt=PROMPT,
        max_tokens=DEFAULT_ANSWER_MAX_TOKENS,
    )
    messages = build_answer_messages("¿X?", kept, system_prompt=PROMPT)
    characters = sum(len(message.content) for message in messages)

    assert kept == tuple(largest)
    assert over == ()
    assert characters == max_chars
    assert characters + DEFAULT_ANSWER_MAX_TOKENS <= LLM_CONTEXT_TOKENS


def test_fragments_that_fit_are_all_kept() -> None:
    chunks = [chunk(1), chunk(2)]

    kept = fit_to_token_budget("¿X?", chunks, system_prompt=PROMPT, max_tokens=1024)

    assert kept == tuple(chunks)


def test_lowest_ranked_fragments_are_dropped_first() -> None:
    chunks = [chunk(1), chunk(2), chunk(3, "x" * 3000)]
    two = build_answer_messages("¿X?", chunks[:2], system_prompt=PROMPT)
    budget = estimate_input_tokens(two) + 1024

    kept = fit_to_token_budget(
        "¿X?", chunks, system_prompt=PROMPT, max_tokens=1024, budget=budget
    )

    assert kept == tuple(chunks[:2])


def test_query_over_budget_drops_fragments_before_calling_the_llm() -> None:
    big = "x" * (MAX_QUERY_TOKENS * CHARS_PER_TOKEN_ESTIMATE)
    llm = FakeLLMClient(responses=[ANSWER])

    outcome = make_use_case([chunk(1), chunk(2, big)], llm).execute(
        AnswerRequest("¿X?")
    )

    assert isinstance(outcome, GeneratedAnswer)
    sent = llm.calls[0][0][-1].content
    assert 'id="F1"' in sent
    assert 'id="F2"' not in sent


def test_query_that_cannot_fit_abstains_without_calling_the_llm() -> None:
    big = "x" * (MAX_QUERY_TOKENS * CHARS_PER_TOKEN_ESTIMATE)
    llm = FakeLLMClient(responses=[ANSWER])

    outcome = make_use_case([chunk(1, big)], llm).execute(AnswerRequest("¿X?"))

    assert isinstance(outcome, Abstention)
    assert outcome.reason is AbstentionReason.COST_LIMIT
    assert llm.calls == []
