"""Unit tests for automatic corpus validation (HU-002-07)."""

import hashlib
import io
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
import yaml

from easyoptics.application.ingestion import IngestCorpusUseCase
from easyoptics.application.validation import ValidateStagingUseCase
from easyoptics.domain.validation import (
    ReviewStatus,
    StagingChunk,
    StagingDocumentBundle,
    StagingDocumentVersion,
)
from easyoptics.infrastructure.admission import check_directory_admission
from easyoptics.infrastructure.chunker import SectionChunker
from easyoptics.infrastructure.manifest import load_source_manifest
from easyoptics.infrastructure.pdf_loader import PdfMinerLoader
from easyoptics.presentation.cli import execute_cli


def _sha256_text(content: str) -> str:
    return hashlib.sha256(content.encode("utf-8")).hexdigest()


def _manifest_entry(
    source_id: str,
    sha256: str,
    *,
    kind: str = "guideline",
    license_name: str = "CC-BY-4.0",
    tdm_reservation: str = "none",
    permission_ref: str | None = None,
    market: str | None = None,
) -> dict[str, Any]:
    entry: dict[str, Any] = {
        "id": source_id,
        "kind": kind,
        "title": f"Title {source_id}",
        "holder": "Example Society",
        "url": "https://example.org/doc.pdf",
        "license": license_name,
        "license_url": "https://creativecommons.org/licenses/by/4.0/",
        "license_checked_at": "2026-12-03",
        "tdm_reservation": tdm_reservation,
        "tdm_checked_at": "2026-12-03",
        "non_commercial": False,
        "language": "en",
        "sha256": sha256,
        "downloaded_at": "2026-12-07",
    }
    if permission_ref is not None:
        entry["permission_ref"] = permission_ref
    if market is not None:
        entry["market"] = market
    elif kind in ("datasheet", "catalog"):
        entry["market"] = "ES"
    if kind == "catalog":
        entry["valid_from"] = "2026-01-01"
    return entry


def _write_manifest(path: Path, entries: list[dict[str, Any]]) -> None:
    path.write_text(
        yaml.safe_dump({"sources": entries}, sort_keys=False),
        encoding="utf-8",
    )


def _make_chunk(
    chunk_id: int,
    *,
    stable_id: str = "doc-a:sec:0:0",
    chunk_index: int = 0,
    section_path: tuple[str, ...] = ("1. Intro",),
    page_start: int = 1,
    page_end: int = 1,
    content: str = "Clinical recommendation text.",
    content_hash: str | None = None,
    status: str = ReviewStatus.STAGING.value,
    has_search_vector: bool = True,
) -> StagingChunk:
    return StagingChunk(
        id=chunk_id,
        stable_id=stable_id,
        chunk_index=chunk_index,
        section_path=section_path,
        page_start=page_start,
        page_end=page_end,
        content=content,
        content_hash=(
            content_hash if content_hash is not None else _sha256_text(content)
        ),
        status=status,
        has_search_vector=has_search_vector,
    )


def _make_bundle(
    *,
    version_id: int = 1,
    source_id: str = "doc-a",
    source_kind: str = "guideline",
    sha256: str = "a" * 64,
    language: str = "en",
    market: str | None = None,
    status: str = ReviewStatus.STAGING.value,
    chunks: tuple[StagingChunk, ...] | None = None,
) -> StagingDocumentBundle:
    version = StagingDocumentVersion(
        id=version_id,
        source_id=source_id,
        source_kind=source_kind,
        sha256=sha256,
        language=language,
        market=market,
        status=status,
    )
    resolved_chunks = (_make_chunk(10),) if chunks is None else chunks
    return StagingDocumentBundle(version=version, chunks=resolved_chunks)


class FakeValidationRepository:
    def __init__(
        self,
        bundles: list[StagingDocumentBundle],
        *,
        fail_promote_ids: set[int] | None = None,
    ) -> None:
        self._bundles = {bundle.version.id: bundle for bundle in bundles}
        self._fail_promote_ids = fail_promote_ids or set()
        self.promoted_ids: list[int] = []

    def list_staging_documents(
        self, source_id: str | None = None
    ) -> tuple[StagingDocumentBundle, ...]:
        items = [
            bundle
            for bundle in self._bundles.values()
            if bundle.version.status == ReviewStatus.STAGING.value
            and (source_id is None or bundle.version.source_id == source_id)
        ]
        return tuple(sorted(items, key=lambda item: item.version.id))

    def promote_to_validated(self, document_version_id: int) -> bool:
        if document_version_id in self._fail_promote_ids:
            return False
        bundle = self._bundles.get(document_version_id)
        if bundle is None or bundle.version.status != ReviewStatus.STAGING.value:
            return False
        self._bundles[document_version_id] = StagingDocumentBundle(
            version=replace(bundle.version, status=ReviewStatus.VALIDATED.value),
            chunks=tuple(
                replace(chunk, status=ReviewStatus.VALIDATED.value)
                for chunk in bundle.chunks
            ),
        )
        self.promoted_ids.append(document_version_id)
        return True

    def status_of(self, document_version_id: int) -> str:
        return self._bundles[document_version_id].version.status


def _make_use_case(repo: FakeValidationRepository) -> ValidateStagingUseCase:
    return ValidateStagingUseCase(
        manifest_loader=load_source_manifest,
        repository=repo,
    )


def _dummy_ingest_use_case() -> IngestCorpusUseCase:
    raise AssertionError("ingest use case should not be invoked during validate")


def test_validate_promotes_valid_guideline_and_datasheet_with_empty_section_path(
    tmp_path: Path,
) -> None:
    manifest_path = tmp_path / "sources.manifest.yaml"
    sha_a = "a" * 64
    sha_b = "b" * 64
    _write_manifest(
        manifest_path,
        [
            _manifest_entry("doc-a", sha_a, kind="guideline"),
            _manifest_entry("sheet-es", sha_b, kind="datasheet", market="ES"),
        ],
    )
    bundle_a = _make_bundle(
        version_id=1,
        source_id="doc-a",
        sha256=sha_a,
        chunks=(
            _make_chunk(
                10,
                stable_id="doc-a:root:0:0",
                chunk_index=0,
                section_path=(),
                content="Repeated note.",
            ),
            _make_chunk(
                11,
                stable_id="doc-a:sec1:0:0",
                chunk_index=1,
                section_path=("1. Scope",),
                content="Repeated note.",
            ),
        ),
    )
    bundle_b = _make_bundle(
        version_id=2,
        source_id="sheet-es",
        source_kind="datasheet",
        sha256=sha_b,
        market="ES",
        chunks=(_make_chunk(20, stable_id="sheet-es:sec1:0:0", chunk_index=0),),
    )

    repo = FakeValidationRepository([bundle_a, bundle_b])
    result = _make_use_case(repo).execute(manifest_path=manifest_path)

    assert not result.has_failures
    assert result.validated_count == 2
    assert result.failed_count == 0
    assert repo.promoted_ids == [1, 2]
    assert repo.status_of(1) == "validated"
    assert repo.status_of(2) == "validated"

    # Re-running when nothing remains in staging is idempotent.
    second = _make_use_case(repo).execute(manifest_path=manifest_path)
    assert not second.has_failures
    assert second.validated_count == 0
    assert second.failed_count == 0


def test_validate_partial_failure_promotes_valid_and_keeps_invalid_in_staging(
    tmp_path: Path,
) -> None:
    manifest_path = tmp_path / "sources.manifest.yaml"
    sha_ok = "a" * 64
    sha_bad = "b" * 64
    _write_manifest(
        manifest_path,
        [
            _manifest_entry("doc-ok", sha_ok),
            _manifest_entry("doc-bad", sha_bad),
        ],
    )
    ok_bundle = _make_bundle(version_id=1, source_id="doc-ok", sha256=sha_ok)
    bad_bundle = _make_bundle(
        version_id=2,
        source_id="doc-bad",
        sha256=sha_bad,
        chunks=(_make_chunk(20, content_hash="0" * 64),),
    )

    repo = FakeValidationRepository([ok_bundle, bad_bundle])
    result = _make_use_case(repo).execute(manifest_path=manifest_path)

    assert result.has_failures
    assert result.validated_count == 1
    assert result.failed_count == 1
    assert repo.promoted_ids == [1]
    assert repo.status_of(1) == "validated"
    assert repo.status_of(2) == "staging"
    assert result.outcomes[1].failures[0].check == "chunk_content_hash"


@pytest.mark.parametrize(
    ("bundle_kwargs", "manifest_entries", "expected_check"),
    [
        (
            {"source_id": "missing-src", "sha256": "a" * 64},
            [],
            "manifest_presence",
        ),
        (
            {"source_id": "no-lic", "sha256": "a" * 64},
            [_manifest_entry("no-lic", "a" * 64, license_name="none")],
            "manifest_rights",
        ),
        (
            {"source_id": "tdm-res", "sha256": "a" * 64},
            [_manifest_entry("tdm-res", "a" * 64, tdm_reservation="reserved")],
            "manifest_rights",
        ),
        (
            {"source_id": "stale", "sha256": "a" * 64},
            [_manifest_entry("stale", "f" * 64)],
            "manifest_sha256",
        ),
        (
            {"source_id": "no-chunks", "sha256": "a" * 64, "chunks": ()},
            [_manifest_entry("no-chunks", "a" * 64)],
            "chunks_present",
        ),
        (
            {
                "source_id": "bad-sha",
                "sha256": "not-a-sha",
            },
            [_manifest_entry("bad-sha", "a" * 64)],
            "document_sha256",
        ),
        (
            {"source_id": "no-lang", "sha256": "a" * 64, "language": "   "},
            [_manifest_entry("no-lang", "a" * 64)],
            "document_language",
        ),
        (
            {
                "source_id": "no-market",
                "source_kind": "datasheet",
                "sha256": "a" * 64,
                "market": None,
            },
            [_manifest_entry("no-market", "a" * 64, kind="datasheet", market="ES")],
            "document_market",
        ),
        (
            {
                "source_id": "blank-chunk",
                "sha256": "a" * 64,
                "chunks": (_make_chunk(10, content="   \n  "),),
            },
            [_manifest_entry("blank-chunk", "a" * 64)],
            "chunk_content",
        ),
        (
            {
                "source_id": "bad-pages",
                "sha256": "a" * 64,
                "chunks": (_make_chunk(10, page_start=3, page_end=2),),
            },
            [_manifest_entry("bad-pages", "a" * 64)],
            "chunk_page_range",
        ),
        (
            {
                "source_id": "gap-index",
                "sha256": "a" * 64,
                "chunks": (
                    _make_chunk(10, stable_id="s:0", chunk_index=0),
                    _make_chunk(11, stable_id="s:2", chunk_index=2),
                ),
            },
            [_manifest_entry("gap-index", "a" * 64)],
            "chunk_index_sequence",
        ),
        (
            {
                "source_id": "dup-stable",
                "sha256": "a" * 64,
                "chunks": (
                    _make_chunk(10, stable_id="s:0", chunk_index=0),
                    _make_chunk(11, stable_id="s:0", chunk_index=1),
                ),
            },
            [_manifest_entry("dup-stable", "a" * 64)],
            "chunk_stable_id",
        ),
        (
            {
                "source_id": "blank-sec",
                "sha256": "a" * 64,
                "chunks": (_make_chunk(10, section_path=("1. Intro", "   ")),),
            },
            [_manifest_entry("blank-sec", "a" * 64)],
            "chunk_section_path",
        ),
        (
            {
                "source_id": "no-tsv",
                "sha256": "a" * 64,
                "chunks": (_make_chunk(10, has_search_vector=False),),
            },
            [_manifest_entry("no-tsv", "a" * 64)],
            "chunk_search_vector",
        ),
        (
            {
                "source_id": "bad-chunk-status",
                "sha256": "a" * 64,
                "chunks": (_make_chunk(10, status="validated"),),
            },
            [_manifest_entry("bad-chunk-status", "a" * 64)],
            "chunk_status",
        ),
    ],
)
def test_validate_blocks_version_in_staging_on_failure(
    tmp_path: Path,
    bundle_kwargs: dict[str, Any],
    manifest_entries: list[dict[str, Any]],
    expected_check: str,
) -> None:
    manifest_path = tmp_path / "sources.manifest.yaml"
    _write_manifest(manifest_path, manifest_entries)
    bundle = _make_bundle(**bundle_kwargs)
    repo = FakeValidationRepository([bundle])

    result = _make_use_case(repo).execute(manifest_path=manifest_path)

    assert result.has_failures
    assert result.validated_count == 0
    assert result.failed_count == 1
    assert repo.promoted_ids == []
    assert repo.status_of(bundle.version.id) == "staging"
    checks = {failure.check for failure in result.outcomes[0].failures}
    assert expected_check in checks


def test_validate_filters_by_source_id(tmp_path: Path) -> None:
    manifest_path = tmp_path / "sources.manifest.yaml"
    sha_a = "a" * 64
    sha_b = "b" * 64
    _write_manifest(
        manifest_path,
        [_manifest_entry("doc-a", sha_a), _manifest_entry("doc-b", sha_b)],
    )
    repo = FakeValidationRepository(
        [
            _make_bundle(version_id=1, source_id="doc-a", sha256=sha_a),
            _make_bundle(version_id=2, source_id="doc-b", sha256=sha_b),
        ]
    )

    result = _make_use_case(repo).execute(
        manifest_path=manifest_path,
        source_id="doc-b",
    )

    assert not result.has_failures
    assert result.validated_count == 1
    assert repo.promoted_ids == [2]
    assert repo.status_of(1) == "staging"
    assert repo.status_of(2) == "validated"


def test_cli_validate_reports_outcomes_and_exit_codes(tmp_path: Path) -> None:
    manifest_path = tmp_path / "sources.manifest.yaml"
    sha_ok = "a" * 64
    sha_bad = "b" * 64
    _write_manifest(
        manifest_path,
        [_manifest_entry("doc-ok", sha_ok), _manifest_entry("doc-bad", sha_bad)],
    )
    repo = FakeValidationRepository(
        [
            _make_bundle(version_id=1, source_id="doc-ok", sha256=sha_ok),
            _make_bundle(
                version_id=2,
                source_id="doc-bad",
                sha256=sha_bad,
                chunks=(),
            ),
        ]
    )
    stdout = io.StringIO()
    stderr = io.StringIO()

    code = execute_cli(
        ["validate", "--manifest", str(manifest_path)],
        ingest_use_case=_dummy_ingest_use_case,
        validate_use_case=_make_use_case(repo),
        stdout=stdout,
        stderr=stderr,
    )

    assert code == 1
    assert "[validated] doc-ok (version=1, chunks=1)" in stdout.getvalue()
    assert "[failed] doc-bad (version=2, chunks=0, failures=1)" in stdout.getvalue()
    assert "Summary: validated=1, failed=1" in stdout.getvalue()
    assert "FAILED [doc-bad v2] chunks_present:" in stderr.getvalue()

    # Filtering by source_id=guia-ok is idempotent since it is already validated.
    ok_stdout = io.StringIO()
    ok_code = execute_cli(
        ["validate", "--manifest", str(manifest_path), "--source-id", "doc-ok"],
        ingest_use_case=_dummy_ingest_use_case,
        validate_use_case=_make_use_case(repo),
        stdout=ok_stdout,
        stderr=io.StringIO(),
    )
    assert ok_code == 0
    assert "Summary: validated=0, failed=0" in ok_stdout.getvalue()

    # Invalid manifest surfaces as CLI exit code 1 with ERROR on stderr.
    manifest_path.write_text("invalid: []\n", encoding="utf-8")
    err_out = io.StringIO()
    bad_code = execute_cli(
        ["validate", "--manifest", str(manifest_path)],
        ingest_use_case=_dummy_ingest_use_case,
        validate_use_case=_make_use_case(repo),
        stdout=io.StringIO(),
        stderr=err_out,
    )
    assert bad_code == 1
    assert "ERROR:" in err_out.getvalue()


def test_ingest_cli_signature_still_works_without_validate_use_case(
    tmp_path: Path,
) -> None:
    data_dir = tmp_path / "data"
    data_dir.mkdir()
    manifest_path = data_dir / "sources.manifest.yaml"
    manifest_path.write_text("sources: []\n", encoding="utf-8")

    # Sanity check that existing `ingest` wiring stays unaffected.
    class _EmptyRepo:
        def find_document_version_id(
            self, source_id: str, sha256: str, content_sha256: str
        ) -> int | None:
            return None

        def ingest_document_version(self, source: Any, sha256: str, chunks: Any) -> int:
            return 1

    use_case = IngestCorpusUseCase(
        manifest_loader=load_source_manifest,
        admission_checker=check_directory_admission,
        pdf_loader=PdfMinerLoader(),
        chunker=SectionChunker(),
        repository=_EmptyRepo(),
    )
    code = execute_cli(
        ["ingest", "--data-dir", str(data_dir), "--manifest", str(manifest_path)],
        ingest_use_case=use_case,
        stdout=io.StringIO(),
        stderr=io.StringIO(),
    )
    assert code == 0
