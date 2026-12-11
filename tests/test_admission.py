import hashlib
from datetime import date
from pathlib import Path

import pytest

from easyoptics.domain.admission import RejectionReason, SourceAdmissionError
from easyoptics.domain.manifest import (
    ManifestSource,
    SourceKind,
    SourceManifest,
    TdmReservation,
)
from easyoptics.infrastructure.admission import (
    admit_source,
    check_directory_admission,
)


def make_source(
    source_id: str,
    payload: bytes,
    *,
    license_name: str = "CC-BY-4.0",
    tdm_reservation: TdmReservation = TdmReservation.NONE,
    permission_ref: str | None = None,
    sha256_override: str | None = None,
) -> ManifestSource:
    digest = sha256_override or hashlib.sha256(payload).hexdigest()
    return ManifestSource(
        id=source_id,
        kind=SourceKind.GUIDELINE,
        title=f"Title for {source_id}",
        holder="Example Society",
        url="https://example.org/doc.pdf",
        doi=None,
        license=license_name,
        license_url="https://creativecommons.org/licenses/by/4.0/",
        license_checked_at=date(2026, 12, 3),
        tdm_reservation=tdm_reservation,
        tdm_checked_at=date(2026, 12, 3),
        permission_ref=permission_ref,
        non_commercial=False,
        language="en",
        market=None,
        valid_from=None,
        sha256=digest,
        downloaded_at=date(2026, 12, 7),
    )


def test_admits_valid_source_matching_manifest_and_sha256(tmp_path: Path) -> None:
    payload = b"%PDF-1.4 valid content"
    pdf_path = tmp_path / "tfos-dews-iii-editorial.pdf"
    pdf_path.write_bytes(payload)
    source = make_source("tfos-dews-iii-editorial", payload)

    admitted = admit_source(pdf_path, SourceManifest(sources=(source,)))

    assert admitted.file_path == pdf_path
    assert admitted.source == source
    assert admitted.sha256 == source.sha256


def test_rejects_file_without_manifest_entry(tmp_path: Path) -> None:
    pdf_path = tmp_path / "unregistered.pdf"
    pdf_path.write_bytes(b"rogue file")

    with pytest.raises(SourceAdmissionError) as exc_info:
        admit_source(pdf_path, SourceManifest(sources=()))

    assert exc_info.value.rejection.reason is RejectionReason.NOT_IN_MANIFEST
    assert exc_info.value.rejection.source_id == "unregistered"


def test_rejects_file_with_mismatched_sha256(tmp_path: Path) -> None:
    payload = b"actual bytes"
    pdf_path = tmp_path / "tampered.pdf"
    pdf_path.write_bytes(payload)
    source = make_source("tampered", payload, sha256_override="0" * 64)

    with pytest.raises(SourceAdmissionError) as exc_info:
        admit_source(pdf_path, SourceManifest(sources=(source,)))

    rejection = exc_info.value.rejection
    assert rejection.reason is RejectionReason.SHA256_MISMATCH
    assert rejection.actual_sha256 == hashlib.sha256(payload).hexdigest()


@pytest.mark.parametrize(
    ("license_name", "tdm", "expected_reason"),
    [
        ("none", TdmReservation.NONE, RejectionReason.MISSING_LICENSE),
        ("None", TdmReservation.NONE, RejectionReason.MISSING_LICENSE),
        ("CC-BY-4.0", TdmReservation.RESERVED, RejectionReason.TDM_RESERVED),
    ],
)
def test_rejects_missing_license_or_tdm_reserved_without_permission(
    tmp_path: Path,
    license_name: str,
    tdm: TdmReservation,
    expected_reason: RejectionReason,
) -> None:
    payload = b"restricted content"
    pdf_path = tmp_path / "restricted.pdf"
    pdf_path.write_bytes(payload)
    source = make_source(
        "restricted",
        payload,
        license_name=license_name,
        tdm_reservation=tdm,
        permission_ref=None,
    )

    with pytest.raises(SourceAdmissionError) as exc_info:
        admit_source(pdf_path, SourceManifest(sources=(source,)))

    assert exc_info.value.rejection.reason is expected_reason


@pytest.mark.parametrize(
    ("license_name", "tdm"),
    [
        ("none", TdmReservation.NONE),
        ("CC-BY-4.0", TdmReservation.RESERVED),
        ("none", TdmReservation.RESERVED),
        ("CC-BY-4.0", TdmReservation.UNKNOWN),
    ],
)
def test_admits_restricted_source_with_permission_ref_and_unknown_tdm(
    tmp_path: Path, license_name: str, tdm: TdmReservation
) -> None:
    payload = b"permitted content"
    pdf_path = tmp_path / "permitted.pdf"
    pdf_path.write_bytes(payload)
    permission = None if tdm is TdmReservation.UNKNOWN else "PERM-2026-001"
    source = make_source(
        "permitted",
        payload,
        license_name=license_name,
        tdm_reservation=tdm,
        permission_ref=permission,
    )

    admitted = admit_source(pdf_path, SourceManifest(sources=(source,)))
    assert admitted.source == source


def test_rejects_missing_file_and_supports_explicit_source_id(tmp_path: Path) -> None:
    with pytest.raises(SourceAdmissionError) as exc_info:
        admit_source(tmp_path / "missing.pdf", SourceManifest(sources=()))
    assert exc_info.value.rejection.reason is RejectionReason.FILE_NOT_FOUND

    payload = b"custom filename bytes"
    pdf_path = tmp_path / "download-copy.pdf"
    pdf_path.write_bytes(payload)
    source = make_source("official-id", payload)

    admitted = admit_source(
        pdf_path, SourceManifest(sources=(source,)), source_id="official-id"
    )
    assert admitted.source.id == "official-id"


def test_directory_admission_separates_admitted_and_rejected_ignoring_manifest(
    tmp_path: Path,
) -> None:
    (tmp_path / "sources.manifest.yaml").write_text("sources: []\n", encoding="utf-8")
    subdir = tmp_path / "tfos"
    subdir.mkdir()

    ok_bytes = b"valid guideline"
    (subdir / "good.pdf").write_bytes(ok_bytes)
    (tmp_path / "rogue.pdf").write_bytes(b"not in manifest")

    bad_hash_bytes = b"modified bytes"
    (tmp_path / "stale.pdf").write_bytes(bad_hash_bytes)

    manifest = SourceManifest(
        sources=(
            make_source("good", ok_bytes),
            make_source("stale", b"original bytes"),
        )
    )

    report = check_directory_admission(tmp_path, manifest)

    assert [item.source.id for item in report.admitted] == ["good"]
    assert {(r.source_id, r.reason) for r in report.rejected} == {
        ("rogue", RejectionReason.NOT_IN_MANIFEST),
        ("stale", RejectionReason.SHA256_MISMATCH),
    }
