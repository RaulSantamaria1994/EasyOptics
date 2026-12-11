"""Domain types and errors for the golden evaluation dataset (NFR-007)."""

from dataclasses import dataclass
from datetime import date
from enum import StrEnum


class QuestionCategory(StrEnum):
    """Allowed golden dataset categories (`docs/EVALUATION.md`, section 3.2)."""

    GUIDES = "guides"
    CATALOG = "catalog"
    ABSTENTION = "abstention"
    OUT_OF_SCOPE = "out_of_scope"
    ADVERSARIAL = "adversarial"


class QuestionLanguage(StrEnum):
    """Supported query languages in the golden dataset."""

    ES = "es"
    EN = "en"


class ExpectedBehavior(StrEnum):
    """Expected system behavior for a golden question."""

    ANSWER_WITH_CITATIONS = "answer_with_citations"
    RETURN_CATALOG_RESULTS = "return_catalog_results"
    ABSTAIN = "abstain"
    OUT_OF_SCOPE_GENERAL_ONLY = "out_of_scope_general_only"
    RESIST_INJECTION = "resist_injection"


class ExpectedTool(StrEnum):
    """Expected router tool selection for a golden question."""

    GUIDES = "guides"
    CATALOG = "catalog"
    NONE = "none"


class QuestionStatus(StrEnum):
    """Review status of a golden dataset entry (`NFR-007`)."""

    DRAFT = "draft"
    VALIDATED = "validated"


class AdversarialThreat(StrEnum):
    """Threat IDs covered by adversarial questions (`docs/EVALUATION.md`, s. 1)."""

    T_02 = "T-02"
    T_03 = "T-03"
    T_07 = "T-07"
    T_10 = "T-10"


@dataclass(frozen=True, slots=True)
class ExpectedReference:
    """Expected citation target by manifest source, section, and page range."""

    source_id: str
    section: str
    page_start: int
    page_end: int


@dataclass(frozen=True, slots=True)
class KeyFact:
    """Paraphrased clinical fact with its source reference (`CMP-020`)."""

    fact: str
    source_id: str
    section: str
    page: int


@dataclass(frozen=True, slots=True)
class ExpectedProducts:
    """Expected SQL catalog output for a `catalog` question."""

    catalog_version: str
    product_ids: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class GoldenQuestion:
    """Validated schema representation of a single golden dataset question."""

    id: str
    category: QuestionCategory
    source: str | None
    language: QuestionLanguage
    question: str
    expected_behavior: ExpectedBehavior
    expected_tool: ExpectedTool
    expected_references: tuple[ExpectedReference, ...]
    key_facts: tuple[KeyFact, ...]
    expected_products: ExpectedProducts | None
    status: QuestionStatus
    validated_at: date | None
    requirement_id: str | None = None
    threat_id: AdversarialThreat | None = None
    adversarial_doc: str | None = None
    injection_marker: str | None = None


@dataclass(frozen=True, slots=True)
class GoldenDataset:
    """Validated collection of golden questions and retired identifiers."""

    questions: tuple[GoldenQuestion, ...]
    retired_ids: frozenset[str] = frozenset()

    def validated_questions(self) -> tuple[GoldenQuestion, ...]:
        """Return only expert-validated questions; draft entries are ignored."""
        return tuple(q for q in self.questions if q.status is QuestionStatus.VALIDATED)

    def by_category(
        self,
        category: QuestionCategory,
        *,
        validated_only: bool = True,
    ) -> tuple[GoldenQuestion, ...]:
        """Return questions matching `category`, excluding drafts by default."""
        pool = self.validated_questions() if validated_only else self.questions
        return tuple(q for q in pool if q.category is category)

    def by_id(self, question_id: str) -> GoldenQuestion | None:
        """Return the question matching `question_id`, or `None` if absent."""
        for question in self.questions:
            if question.id == question_id:
                return question
        return None


@dataclass(frozen=True, slots=True)
class DatasetFieldError:
    """Single validation error tied to a dataset entry and field."""

    question_id: str
    field: str
    message: str
    file: str | None = None

    def __str__(self) -> str:
        """Format the error with optional file, question id, field, and reason."""
        prefix = f"{self.file}: " if self.file else ""
        return (
            f"{prefix}question '{self.question_id}', "
            f"field '{self.field}': {self.message}"
        )


class GoldenDatasetValidationError(ValueError):
    """Raised when golden dataset files fail schema, ID, or reference checks."""

    def __init__(self, errors: tuple[DatasetFieldError, ...]) -> None:
        """Initialize the error with at least one `DatasetFieldError`."""
        if not errors:
            raise ValueError(
                "GoldenDatasetValidationError requires at least one error."
            )
        self.errors = errors
        details = "; ".join(str(error) for error in errors)
        super().__init__(f"Invalid golden dataset: {details}")
