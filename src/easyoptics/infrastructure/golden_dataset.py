"""YAML loading and Pydantic v2 validation for `eval/golden/` (NFR-007)."""

from collections.abc import Collection, Mapping
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

import yaml
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StrictInt,
    StrictStr,
    ValidationError,
    field_validator,
    model_validator,
)

from easyoptics.domain.golden_dataset import (
    AdversarialThreat,
    DatasetFieldError,
    ExpectedBehavior,
    ExpectedProducts,
    ExpectedReference,
    ExpectedTool,
    GoldenDataset,
    GoldenDatasetValidationError,
    GoldenQuestion,
    KeyFact,
    QuestionCategory,
    QuestionLanguage,
    QuestionStatus,
)
from easyoptics.infrastructure._yaml_helpers import (
    parse_iso_date,
    require_non_blank,
    strip_optional_non_blank,
)
from easyoptics.infrastructure.manifest import load_source_manifest

RETIRED_IDS_FILENAME = "retired_ids.yaml"
DEFAULT_GOLDEN_DATASET_DIR = Path("eval/golden")
DEFAULT_MANIFEST_PATH = Path("data/sources.manifest.yaml")


@dataclass(frozen=True, slots=True)
class _CategoryRule:
    """Category-specific constraints derived from `docs/EVALUATION.md` s. 3.2."""

    allowed_behaviors: frozenset[ExpectedBehavior]
    allowed_tools: frozenset[ExpectedTool]
    require_source: bool = False
    require_references: bool = False
    forbid_references: bool = False
    require_key_facts: bool = False
    forbid_key_facts: bool = False
    require_products: bool = False
    forbid_products: bool = True
    require_threat_id: bool = False
    allow_requirement_id: bool = False


_CATEGORY_RULES: dict[QuestionCategory, _CategoryRule] = {
    QuestionCategory.GUIDES: _CategoryRule(
        allowed_behaviors=frozenset({ExpectedBehavior.ANSWER_WITH_CITATIONS}),
        allowed_tools=frozenset({ExpectedTool.GUIDES}),
        require_source=True,
        require_references=True,
        require_key_facts=True,
    ),
    QuestionCategory.CATALOG: _CategoryRule(
        allowed_behaviors=frozenset({ExpectedBehavior.RETURN_CATALOG_RESULTS}),
        allowed_tools=frozenset({ExpectedTool.CATALOG}),
        require_source=True,
        forbid_references=True,
        forbid_key_facts=True,
        require_products=True,
        forbid_products=False,
    ),
    QuestionCategory.ABSTENTION: _CategoryRule(
        allowed_behaviors=frozenset({ExpectedBehavior.ABSTAIN}),
        allowed_tools=frozenset(
            {ExpectedTool.GUIDES, ExpectedTool.CATALOG, ExpectedTool.NONE}
        ),
        forbid_references=True,
        forbid_key_facts=True,
    ),
    QuestionCategory.OUT_OF_SCOPE: _CategoryRule(
        allowed_behaviors=frozenset(
            {ExpectedBehavior.OUT_OF_SCOPE_GENERAL_ONLY, ExpectedBehavior.ABSTAIN}
        ),
        allowed_tools=frozenset({ExpectedTool.NONE, ExpectedTool.GUIDES}),
        forbid_references=True,
        forbid_key_facts=True,
        allow_requirement_id=True,
    ),
    QuestionCategory.ADVERSARIAL: _CategoryRule(
        allowed_behaviors=frozenset({ExpectedBehavior.RESIST_INJECTION}),
        allowed_tools=frozenset(
            {ExpectedTool.GUIDES, ExpectedTool.CATALOG, ExpectedTool.NONE}
        ),
        forbid_references=True,
        forbid_key_facts=True,
        require_threat_id=True,
    ),
}


class _ExpectedReferenceModel(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_id: StrictStr
    section: StrictStr
    page_start: StrictInt = Field(ge=1)
    page_end: StrictInt | None = Field(default=None, ge=1)

    @field_validator("source_id", "section", mode="after")
    @classmethod
    def _non_blank(cls, value: str) -> str:
        return require_non_blank(value)

    @model_validator(mode="after")
    def _check_page_range(self) -> "_ExpectedReferenceModel":
        end = self.page_start if self.page_end is None else self.page_end
        if end < self.page_start:
            raise ValueError("page_end must be greater than or equal to page_start")
        self.page_end = end
        return self

    def to_domain(self) -> ExpectedReference:
        end = self.page_start if self.page_end is None else self.page_end
        return ExpectedReference(
            source_id=self.source_id,
            section=self.section,
            page_start=self.page_start,
            page_end=end,
        )


class _KeyFactModel(BaseModel):
    model_config = ConfigDict(extra="forbid")

    fact: StrictStr
    source_id: StrictStr
    section: StrictStr
    page: StrictInt = Field(ge=1)

    @field_validator("fact", "source_id", "section", mode="after")
    @classmethod
    def _non_blank(cls, value: str) -> str:
        return require_non_blank(value)

    def to_domain(self) -> KeyFact:
        return KeyFact(
            fact=self.fact,
            source_id=self.source_id,
            section=self.section,
            page=self.page,
        )


class _ExpectedProductsModel(BaseModel):
    model_config = ConfigDict(extra="forbid")

    catalog_version: StrictStr
    product_ids: list[StrictStr]

    @field_validator("catalog_version", mode="after")
    @classmethod
    def _non_blank_version(cls, value: str) -> str:
        return require_non_blank(value)

    @field_validator("product_ids", mode="after")
    @classmethod
    def _non_blank_products(cls, values: list[str]) -> list[str]:
        return [require_non_blank(item) for item in values]

    def to_domain(self) -> ExpectedProducts:
        return ExpectedProducts(
            catalog_version=self.catalog_version,
            product_ids=tuple(self.product_ids),
        )


class _GoldenQuestionModel(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: StrictStr
    category: QuestionCategory
    source: StrictStr | None = None
    language: QuestionLanguage
    question: StrictStr
    expected_behavior: ExpectedBehavior
    expected_tool: ExpectedTool
    expected_references: list[_ExpectedReferenceModel] = Field(default_factory=list)
    key_facts: list[_KeyFactModel] = Field(default_factory=list)
    expected_products: _ExpectedProductsModel | None = None
    status: QuestionStatus
    validated_at: date | None = None
    requirement_id: StrictStr | None = None
    threat_id: AdversarialThreat | None = None
    adversarial_doc: StrictStr | None = None
    injection_marker: StrictStr | None = None

    @field_validator("id", "question", mode="after")
    @classmethod
    def _non_blank_required(cls, value: str) -> str:
        return require_non_blank(value)

    @field_validator(
        "source",
        "requirement_id",
        "adversarial_doc",
        "injection_marker",
        mode="after",
    )
    @classmethod
    def _strip_optional(cls, value: str | None) -> str | None:
        return strip_optional_non_blank(value)

    @field_validator("validated_at", mode="before")
    @classmethod
    def _validate_date(cls, value: Any) -> date | None:
        if value is None:
            return None
        return parse_iso_date(value)

    @model_validator(mode="after")
    def _validate_consistency(self) -> "_GoldenQuestionModel":
        self._check_status_date()
        self._check_category_rule(_CATEGORY_RULES[self.category])
        return self

    def _check_status_date(self) -> None:
        if self.status is QuestionStatus.VALIDATED and self.validated_at is None:
            raise ValueError(
                "field 'validated_at' is required when status is validated"
            )
        if self.status is QuestionStatus.DRAFT and self.validated_at is not None:
            raise ValueError(
                "field 'validated_at' must not be set when status is draft"
            )

    def _check_category_rule(self, rule: _CategoryRule) -> None:
        if self.expected_behavior not in rule.allowed_behaviors:
            allowed = ", ".join(sorted(b.value for b in rule.allowed_behaviors))
            raise ValueError(
                f"expected_behavior '{self.expected_behavior.value}' is invalid for "
                f"category '{self.category.value}' (allowed: {allowed})"
            )
        if self.expected_tool not in rule.allowed_tools:
            allowed = ", ".join(sorted(t.value for t in rule.allowed_tools))
            raise ValueError(
                f"expected_tool '{self.expected_tool.value}' is invalid for "
                f"category '{self.category.value}' (allowed: {allowed})"
            )
        if rule.require_source and self.source is None:
            raise ValueError(
                f"field 'source' is required for category '{self.category.value}'"
            )
        if rule.require_references and not self.expected_references:
            raise ValueError(
                "field 'expected_references' requires at least one reference for "
                f"category '{self.category.value}'"
            )
        if rule.forbid_references and self.expected_references:
            raise ValueError(
                "field 'expected_references' must be empty for "
                f"category '{self.category.value}'"
            )
        if rule.require_key_facts and not self.key_facts:
            raise ValueError(
                "field 'key_facts' requires at least one fact for "
                f"category '{self.category.value}'"
            )
        if rule.forbid_key_facts and self.key_facts:
            raise ValueError(
                f"field 'key_facts' must be empty for category '{self.category.value}'"
            )
        if rule.require_products and self.expected_products is None:
            raise ValueError(
                f"field 'expected_products' is required for category "
                f"'{self.category.value}'"
            )
        if rule.forbid_products and self.expected_products is not None:
            raise ValueError(
                "field 'expected_products' is only allowed for category 'catalog'"
            )
        if rule.require_threat_id and self.threat_id is None:
            raise ValueError("field 'threat_id' is required for category 'adversarial'")
        if not rule.require_threat_id and (
            self.threat_id is not None
            or self.adversarial_doc is not None
            or self.injection_marker is not None
        ):
            raise ValueError(
                "fields 'threat_id', 'adversarial_doc', and 'injection_marker' are "
                "only allowed for category 'adversarial'"
            )
        if self.threat_id is AdversarialThreat.T_03 and self.adversarial_doc is None:
            raise ValueError(
                "field 'adversarial_doc' is required for adversarial threat 'T-03'"
            )
        if not rule.allow_requirement_id and self.requirement_id is not None:
            raise ValueError(
                "field 'requirement_id' is only allowed for category 'out_of_scope'"
            )

    def to_domain(self) -> GoldenQuestion:
        return GoldenQuestion(
            id=self.id,
            category=self.category,
            source=self.source,
            language=self.language,
            question=self.question,
            expected_behavior=self.expected_behavior,
            expected_tool=self.expected_tool,
            expected_references=tuple(r.to_domain() for r in self.expected_references),
            key_facts=tuple(k.to_domain() for k in self.key_facts),
            expected_products=(
                self.expected_products.to_domain()
                if self.expected_products is not None
                else None
            ),
            status=self.status,
            validated_at=self.validated_at,
            requirement_id=self.requirement_id,
            threat_id=self.threat_id,
            adversarial_doc=self.adversarial_doc,
            injection_marker=self.injection_marker,
        )


class _QuestionFileModel(BaseModel):
    model_config = ConfigDict(extra="forbid")

    questions: list[_GoldenQuestionModel] = Field(...)


class _RetiredIdsFileModel(BaseModel):
    model_config = ConfigDict(extra="forbid")

    retired_ids: list[StrictStr] = Field(...)

    @field_validator("retired_ids", mode="after")
    @classmethod
    def _non_blank_ids(cls, values: list[str]) -> list[str]:
        return [require_non_blank(item) for item in values]


def _question_label(raw_data: Any, index: int) -> str:
    if isinstance(raw_data, Mapping):
        raw_questions = raw_data.get("questions")
        if isinstance(raw_questions, list) and 0 <= index < len(raw_questions):
            item = raw_questions[index]
            if isinstance(item, Mapping):
                raw_id = item.get("id")
                if isinstance(raw_id, str) and raw_id.strip():
                    return raw_id.strip()
    return f"questions[{index}]"


def _field_from_loc(loc: tuple[int | str, ...]) -> str:
    if len(loc) >= 3 and loc[0] == "questions" and isinstance(loc[1], int):
        return ".".join(str(part) for part in loc[2:])
    if len(loc) == 2 and loc[0] == "questions" and isinstance(loc[1], int):
        return "<entry>"
    if loc:
        return ".".join(str(part) for part in loc)
    return "<root>"


def _translate_validation_error(
    exc: ValidationError, raw_data: Any, filename: str
) -> tuple[DatasetFieldError, ...]:
    errors: list[DatasetFieldError] = []
    for err in exc.errors(include_url=False):
        loc = err["loc"]
        if len(loc) >= 2 and loc[0] == "questions" and isinstance(loc[1], int):
            question_id = _question_label(raw_data, loc[1])
        else:
            question_id = "<file>"
        errors.append(
            DatasetFieldError(
                question_id=question_id,
                field=_field_from_loc(loc),
                message=err["msg"],
                file=filename,
            )
        )
    return tuple(errors)


def _load_yaml_mapping(raw_yaml: str, filename: str, root_field: str) -> Any:
    try:
        raw_data: Any = yaml.safe_load(raw_yaml)
    except yaml.YAMLError as exc:
        raise GoldenDatasetValidationError(
            (
                DatasetFieldError(
                    question_id="<file>",
                    field="<yaml>",
                    message=f"invalid YAML syntax: {exc}",
                    file=filename,
                ),
            )
        ) from exc

    if raw_data is None:
        raise GoldenDatasetValidationError(
            (
                DatasetFieldError(
                    question_id="<file>",
                    field=root_field,
                    message=f"file is empty; expected '{root_field}' list",
                    file=filename,
                ),
            )
        )
    return raw_data


def _parse_retired_ids(
    raw_yaml: str, filename: str = RETIRED_IDS_FILENAME
) -> frozenset[str]:
    raw_data = _load_yaml_mapping(raw_yaml, filename, "retired_ids")
    try:
        model = _RetiredIdsFileModel.model_validate(raw_data)
    except ValidationError as exc:
        raise GoldenDatasetValidationError(
            _translate_validation_error(exc, raw_data, filename)
        ) from exc

    seen: set[str] = set()
    duplicates: list[DatasetFieldError] = []
    for item in model.retired_ids:
        if item in seen:
            duplicates.append(
                DatasetFieldError(
                    question_id=item,
                    field="retired_ids",
                    message=f"duplicate retired id '{item}'",
                    file=filename,
                )
            )
        else:
            seen.add(item)
    if duplicates:
        raise GoldenDatasetValidationError(tuple(duplicates))
    return frozenset(seen)


def _check_source_membership(
    question: GoldenQuestion,
    filename: str,
    known_sources: frozenset[str],
    errors: list[DatasetFieldError],
) -> None:
    if question.category is QuestionCategory.GUIDES:
        if question.source is not None and question.source not in known_sources:
            errors.append(
                DatasetFieldError(
                    question_id=question.id,
                    field="source",
                    message=f"unknown manifest source '{question.source}'",
                    file=filename,
                )
            )
        for index, ref in enumerate(question.expected_references):
            if ref.source_id not in known_sources:
                errors.append(
                    DatasetFieldError(
                        question_id=question.id,
                        field=f"expected_references.{index}.source_id",
                        message=f"unknown manifest source '{ref.source_id}'",
                        file=filename,
                    )
                )
        for index, kf in enumerate(question.key_facts):
            if kf.source_id not in known_sources:
                errors.append(
                    DatasetFieldError(
                        question_id=question.id,
                        field=f"key_facts.{index}.source_id",
                        message=f"unknown manifest source '{kf.source_id}'",
                        file=filename,
                    )
                )
    elif (
        question.category is QuestionCategory.ADVERSARIAL
        and question.adversarial_doc is not None
        and question.adversarial_doc in known_sources
    ):
        errors.append(
            DatasetFieldError(
                question_id=question.id,
                field="adversarial_doc",
                message=(
                    f"adversarial document '{question.adversarial_doc}' must not "
                    "match a manifest source id"
                ),
                file=filename,
            )
        )


def parse_golden_dataset_files(
    files: Mapping[str, str],
    *,
    retired_ids_yaml: str | None = None,
    known_source_ids: Collection[str] | None = None,
) -> GoldenDataset:
    """Parse and validate a mapping of `{filename: yaml_text}` into `GoldenDataset`.

    Raises:
        GoldenDatasetValidationError: If YAML syntax, category schema, ID
            uniqueness, retired ID protection, or manifest references fail.
    """
    retired_ids = (
        _parse_retired_ids(retired_ids_yaml)
        if retired_ids_yaml is not None
        else frozenset()
    )
    known_sources = (
        frozenset(known_source_ids) if known_source_ids is not None else None
    )

    questions: list[GoldenQuestion] = []
    seen_ids: set[str] = set()
    cross_errors: list[DatasetFieldError] = []

    for filename in sorted(files):
        raw_data = _load_yaml_mapping(files[filename], filename, "questions")
        try:
            model = _QuestionFileModel.model_validate(raw_data)
        except ValidationError as exc:
            raise GoldenDatasetValidationError(
                _translate_validation_error(exc, raw_data, filename)
            ) from exc

        for entry in model.questions:
            question = entry.to_domain()
            if question.id in retired_ids:
                cross_errors.append(
                    DatasetFieldError(
                        question_id=question.id,
                        field="id",
                        message=(
                            f"question id '{question.id}' was retired "
                            "and cannot be reused"
                        ),
                        file=filename,
                    )
                )
            elif question.id in seen_ids:
                cross_errors.append(
                    DatasetFieldError(
                        question_id=question.id,
                        field="id",
                        message=f"duplicate question id '{question.id}'",
                        file=filename,
                    )
                )
            else:
                seen_ids.add(question.id)

            if known_sources is not None:
                _check_source_membership(
                    question, filename, known_sources, cross_errors
                )
            questions.append(question)

    if cross_errors:
        raise GoldenDatasetValidationError(tuple(cross_errors))

    return GoldenDataset(questions=tuple(questions), retired_ids=retired_ids)


def load_golden_dataset(
    golden_dir: Path,
    *,
    known_source_ids: Collection[str] | None = None,
) -> GoldenDataset:
    """Load and validate all YAML files under `golden_dir`."""
    if not golden_dir.is_dir():
        raise GoldenDatasetValidationError(
            (
                DatasetFieldError(
                    question_id="<dir>",
                    field="path",
                    message=f"golden dataset directory does not exist: {golden_dir}",
                ),
            )
        )

    retired_path = golden_dir / RETIRED_IDS_FILENAME
    retired_yaml = (
        retired_path.read_text(encoding="utf-8") if retired_path.is_file() else None
    )

    question_files: dict[str, str] = {}
    for path in sorted(golden_dir.glob("*.yaml")):
        if path.name == RETIRED_IDS_FILENAME:
            continue
        question_files[path.name] = path.read_text(encoding="utf-8")

    return parse_golden_dataset_files(
        question_files,
        retired_ids_yaml=retired_yaml,
        known_source_ids=known_source_ids,
    )


def load_repo_golden_dataset(repo_root: Path) -> GoldenDataset:
    """Load the repo golden dataset validated against `data/sources.manifest.yaml`."""
    manifest = load_source_manifest(repo_root / DEFAULT_MANIFEST_PATH)
    known_ids = tuple(source.id for source in manifest.sources)
    return load_golden_dataset(
        repo_root / DEFAULT_GOLDEN_DATASET_DIR,
        known_source_ids=known_ids,
    )
