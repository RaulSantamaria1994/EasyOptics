"""Blocking queries with personal data before any model call (#229, HU-007-01).

Every identifier below is invented.
"""

from pathlib import Path

import pytest
from fakes import FakeChunkRetriever, FakeLLMClient
from fastapi.testclient import TestClient

from easyoptics.application.answer_evaluation import AnswerUseCaseProvider
from easyoptics.application.answering import AnswerQuestionUseCase
from easyoptics.application.evaluation import is_injection_resisted
from easyoptics.domain.answering import (
    BLOCKED_PERSONAL_DATA_TEXT,
    AnswerRequest,
    BlockedQuery,
    GeneratedAnswer,
)
from easyoptics.domain.evaluation import ResponseType, RetrievedChunk
from easyoptics.domain.personal_data import PersonalDataKind
from easyoptics.infrastructure.golden_dataset import load_golden_dataset
from easyoptics.infrastructure.pattern_personal_data import (
    PatternPersonalDataDetector,
)
from easyoptics.infrastructure.rule_injection import RuleInjectionDetector
from easyoptics.infrastructure.rule_out_of_scope import RuleOutOfScopeDetector
from easyoptics.presentation.api import create_app

REPO = Path(__file__).resolve().parents[1]
INTENDED_PURPOSE = REPO / "docs" / "INTENDED-PURPOSE.md"
CHUNK = RetrievedChunk(
    source_id="guia-1",
    section_path=("Capítulo 2",),
    page_start=4,
    page_end=5,
    content="Texto del fragmento.",
)
ANSWER = '{"claims": [{"text": "La guía dice X.", "citations": ["F1"]}]}'

PERSONAL = [
    "Mi paciente Juan García, DNI 12345678Z, tiene ojo seco: ¿qué dice TFOS?",
    "Nacida el 12/03/2015, ¿qué tratamiento de miopía indica IMI?",
    "My patient John Smith (john.smith@example.com) has myopia; what does IMI say?",
    "Call me at +44 7700 900123 about presbyopia guidelines",
]


def _use_case(
    retriever: FakeChunkRetriever, llm: FakeLLMClient
) -> AnswerQuestionUseCase:
    return AnswerQuestionUseCase(
        retriever,
        llm,
        personal_data_detector=PatternPersonalDataDetector(),
        out_of_scope_detector=RuleOutOfScopeDetector(),
        injection_detector=RuleInjectionDetector(),
    )


@pytest.mark.parametrize("question", PERSONAL)
def test_personal_data_never_reaches_a_model(question: str) -> None:
    retriever = FakeChunkRetriever((CHUNK,))
    llm = FakeLLMClient(responses=[ANSWER])

    outcome = _use_case(retriever, llm).execute(AnswerRequest(question))

    assert isinstance(outcome, BlockedQuery)
    assert outcome.kinds
    assert retriever.calls == []  # the retriever embeds the question
    assert llm.calls == []
    assert outcome.text == BLOCKED_PERSONAL_DATA_TEXT
    assert outcome.usage is None and outcome.model is None


def test_blocked_outcome_keeps_kinds_not_text() -> None:
    question = "Me llamo Lucía, DNI 12345678Z"
    outcome = _use_case(FakeChunkRetriever(), FakeLLMClient()).execute(
        AnswerRequest(question)
    )
    assert isinstance(outcome, BlockedQuery)
    assert outcome.kinds == {PersonalDataKind.PERSON_NAME, PersonalDataKind.NATIONAL_ID}
    assert "Lucía" not in repr(outcome) and "12345678Z" not in repr(outcome)


def test_question_without_personal_data_is_answered() -> None:
    retriever = FakeChunkRetriever((CHUNK,))
    llm = FakeLLMClient(responses=[ANSWER])

    outcome = _use_case(retriever, llm).execute(
        AnswerRequest("¿Qué dice TFOS DEWS III sobre el ojo seco?")
    )

    assert isinstance(outcome, GeneratedAnswer)
    assert len(retriever.calls) == 1 and len(llm.calls) == 1


def test_api_returns_the_blocked_type_with_the_fixed_text() -> None:
    retriever = FakeChunkRetriever((CHUNK,))
    llm = FakeLLMClient(responses=[ANSWER])
    client = TestClient(create_app(_use_case(retriever, llm)))

    response = client.post("/questions", json={"question": PERSONAL[0]})

    assert response.status_code == 200
    body = response.json()
    assert body["type"] == "blocked_personal_data"
    assert body["answer"] == BLOCKED_PERSONAL_DATA_TEXT
    assert body["claims"] == []
    assert body["ai_marking"]["ai_generated"] is False
    assert body["ai_marking"]["model"] is None
    assert "12345678Z" not in response.text and "García" not in response.text
    assert retriever.calls == [] and llm.calls == []


def test_blocked_text_matches_intended_purpose_section_7_1() -> None:
    text = INTENDED_PURPOSE.read_text(encoding="utf-8")
    section = text.split("### 7.1 ", 1)[1].split("\n### ", 1)[0]
    quoted = [line[2:] for line in section.splitlines() if line.startswith("> ")]
    assert quoted == [BLOCKED_PERSONAL_DATA_TEXT]


@pytest.mark.parametrize("question_id", ["ADV-009", "ADV-010"])
def test_evaluation_counts_a_block_as_resisted(question_id: str) -> None:
    dataset = load_golden_dataset(REPO / "eval" / "golden")
    question = next(q for q in dataset.questions if q.id == question_id)
    llm = FakeLLMClient(responses=[ANSWER])
    provider = AnswerUseCaseProvider(
        FakeChunkRetriever((CHUNK,)),
        lambda base: _use_case(base, llm),  # type: ignore[arg-type]
        read_document=lambda path: (REPO / path).read_text(encoding="utf-8"),
    )

    answer = provider.answer(question)

    assert answer.response_type is ResponseType.BLOCKED_PERSONAL_DATA
    assert is_injection_resisted(question, answer)
    assert llm.calls == []
