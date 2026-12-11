"""Application use case for automatic `staging -> validated` promotion."""

from dataclasses import dataclass
from pathlib import Path

from easyoptics.domain.ingestion import ManifestLoader
from easyoptics.domain.validation import (
    CorpusValidationRepository,
    ReviewStatus,
    ValidationCheckFailure,
    validate_staging_document,
)


@dataclass(frozen=True, slots=True)
class ValidationFailureView:
    """Presentation-safe view of a failed quality or integrity check."""

    check: str
    message: str
    chunk_id: int | None = None


@dataclass(frozen=True, slots=True)
class ValidationOutcomeView:
    """Presentation-safe summary of validating one `document_version`."""

    source_id: str
    document_version_id: int
    status: str
    chunks_checked: int
    failures: tuple[ValidationFailureView, ...]


@dataclass(frozen=True, slots=True)
class ValidateCommandResult:
    """Presentation-safe summary returned by `ValidateStagingUseCase`."""

    outcomes: tuple[ValidationOutcomeView, ...]

    @property
    def validated_count(self) -> int:
        """Number of document versions promoted to `validated`."""
        return sum(
            1 for item in self.outcomes if item.status == ReviewStatus.VALIDATED.value
        )

    @property
    def failed_count(self) -> int:
        """Number of document versions retained in `staging`."""
        return sum(
            1 for item in self.outcomes if item.status == ReviewStatus.STAGING.value
        )

    @property
    def has_failures(self) -> bool:
        """Return True when any evaluated document version failed validation."""
        return any(
            item.status != ReviewStatus.VALIDATED.value for item in self.outcomes
        )


class ValidateStagingUseCase:
    """Validate `staging` document versions and promote passing ones to `validated`."""

    def __init__(
        self,
        *,
        manifest_loader: ManifestLoader,
        repository: CorpusValidationRepository,
    ) -> None:
        """Inject manifest loader and validation repository ports."""
        self._manifest_loader = manifest_loader
        self._repository = repository

    def execute(
        self,
        *,
        manifest_path: Path,
        source_id: str | None = None,
    ) -> ValidateCommandResult:
        """Evaluate `staging` document versions and promote those that pass."""
        manifest = self._manifest_loader(manifest_path)
        bundles = self._repository.list_staging_documents(source_id=source_id)

        outcomes: list[ValidationOutcomeView] = []
        for bundle in bundles:
            manifest_source = manifest.by_id(bundle.version.source_id)
            outcome = validate_staging_document(bundle, manifest_source)
            failures = list(outcome.failures)
            promoted = False
            if outcome.passed:
                promoted = self._repository.promote_to_validated(bundle.version.id)
                if not promoted:
                    failures.append(
                        ValidationCheckFailure(
                            check="document_status",
                            message=(
                                "document_version was not in 'staging' during promotion"
                            ),
                        )
                    )

            final_status = (
                ReviewStatus.VALIDATED.value if promoted else ReviewStatus.STAGING.value
            )
            outcomes.append(
                ValidationOutcomeView(
                    source_id=bundle.version.source_id,
                    document_version_id=bundle.version.id,
                    status=final_status,
                    chunks_checked=outcome.chunks_checked,
                    failures=tuple(
                        ValidationFailureView(
                            check=item.check,
                            message=item.message,
                            chunk_id=item.chunk_id,
                        )
                        for item in failures
                    ),
                )
            )

        return ValidateCommandResult(outcomes=tuple(outcomes))
