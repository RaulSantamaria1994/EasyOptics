"""Tests for the synthetic volume data generator (#257)."""

import math
import re
from collections.abc import Iterator
from uuid import uuid4

import generate_volume_data as gvd
import psycopg
import pytest
from alembic import command

from easyoptics.infrastructure.vector_retriever import REFERENCE_HEADING_PATTERN

PASSWORD = uuid4().hex  # made up on every run, never a real one
# Pieces of a made-up password that holds "@" and ":", which no message may show.
PIECES = (uuid4().hex[:12], uuid4().hex[:12], uuid4().hex[:12])
VOLUME_URL = f"postgresql+psycopg://owner:{PASSWORD}@db-a:5432/easyoptics_volume"
DEV_URL = f"postgresql+psycopg://owner:{PASSWORD}@db-a:5432/easyoptics"
TEST_URL = f"postgresql+psycopg://owner:{PASSWORD}@db-a:5432/easyoptics_test"


def _env(**overrides: str | None) -> dict[str, str]:
    env = {
        gvd.VOLUME_URL_VAR: VOLUME_URL,
        gvd.DATABASE_URL_VAR: DEV_URL,
        gvd.TEST_DATABASE_URL_VAR: TEST_URL,
    }
    for key, value in overrides.items():
        if value is None:
            env.pop(key, None)
        else:
            env[key] = value
    return env


@pytest.fixture
def no_connection(monkeypatch: pytest.MonkeyPatch) -> Iterator[list[str]]:
    """Fail if the script opens a connection or runs a migration."""
    calls: list[str] = []

    def connect(*args: object, **kwargs: object) -> None:
        calls.append("connect")
        raise AssertionError("a connection was opened")

    def upgrade(*args: object, **kwargs: object) -> None:
        calls.append("upgrade")
        raise AssertionError("a migration was run")

    monkeypatch.setattr(psycopg, "connect", connect)
    monkeypatch.setattr(command, "upgrade", upgrade)
    yield calls


UNSAFE_TARGETS = {
    "volume url missing": _env(**{gvd.VOLUME_URL_VAR: None}),
    "volume url empty": _env(**{gvd.VOLUME_URL_VAR: ""}),
    "development url missing": _env(**{gvd.DATABASE_URL_VAR: None}),
    "no volume suffix": _env(
        **{gvd.VOLUME_URL_VAR: f"postgresql+psycopg://o:{PASSWORD}@db-a/scratch_db"}
    ),
    "suffix in the middle": _env(
        **{gvd.VOLUME_URL_VAR: f"postgresql+psycopg://o:{PASSWORD}@db-a/x_volume_y"}
    ),
    "real name with suffix, other host and user": _env(
        **{
            gvd.DATABASE_URL_VAR: f"postgresql+psycopg://a:{PASSWORD}@h1/real_volume",
            gvd.VOLUME_URL_VAR: f"postgresql+psycopg://b:{PASSWORD}@h2/real_volume",
        }
    ),
    "real name, different case": _env(
        **{
            gvd.DATABASE_URL_VAR: f"postgresql+psycopg://a:{PASSWORD}@h1/Real_Volume",
            gvd.VOLUME_URL_VAR: f"postgresql+psycopg://b:{PASSWORD}@h2/real_volume",
        }
    ),
    "test name with suffix, other host and user": _env(
        **{
            gvd.TEST_DATABASE_URL_VAR: f"postgresql+psycopg://a:{PASSWORD}@h1/t_volume",
            gvd.VOLUME_URL_VAR: f"postgresql+psycopg://b:{PASSWORD}@h2/t_volume",
        }
    ),
    "not a url": _env(**{gvd.VOLUME_URL_VAR: f"not a url {PASSWORD}"}),
    "no database name": _env(
        **{gvd.VOLUME_URL_VAR: f"postgresql+psycopg://o:{PASSWORD}@db-a:5432"}
    ),
    "dbname parameter in the volume url": _env(
        **{gvd.VOLUME_URL_VAR: f"{VOLUME_URL}?dbname=easyoptics"}
    ),
    "dbname parameter in the development url": _env(
        **{gvd.DATABASE_URL_VAR: f"{DEV_URL}?sslmode=prefer&dbname=other"}
    ),
    "dbname parameter in the test url": _env(
        **{gvd.TEST_DATABASE_URL_VAR: f"{TEST_URL}?dbname=other"}
    ),
}


@pytest.mark.parametrize("env", UNSAFE_TARGETS.values(), ids=UNSAFE_TARGETS.keys())
def test_unsafe_target_is_rejected_before_connecting(
    env: dict[str, str],
    no_connection: list[str],
    capsys: pytest.CaptureFixture[str],
) -> None:
    code = gvd.main(["--documents", "2", "--chunks", "4"], env)

    captured = capsys.readouterr()
    assert code == 1
    assert no_connection == []
    assert captured.err.startswith("error:")
    assert PASSWORD not in captured.out + captured.err


def _malformed(kind: str) -> str:
    first, second, third = PIECES
    return {
        "port not a number": f"postgresql+psycopg://o:{first}@db-a:54x2/x_volume",
        "at sign and colon in the password": (
            f"postgresql+psycopg://o:{first}@{second}:{third}@db-a:5432/x_volume"
        ),
        "at sign in the password": (
            f"postgresql+psycopg://o:{first}@{second}@db-a/x_volume"
        ),
    }[kind]


@pytest.mark.parametrize(
    "variable", [gvd.VOLUME_URL_VAR, gvd.DATABASE_URL_VAR, gvd.TEST_DATABASE_URL_VAR]
)
@pytest.mark.parametrize(
    "kind",
    [
        "port not a number",
        "at sign and colon in the password",
        "at sign in the password",
    ],
)
def test_malformed_url_is_rejected_without_showing_any_part_of_it(
    variable: str,
    kind: str,
    no_connection: list[str],
    capsys: pytest.CaptureFixture[str],
) -> None:
    code = gvd.main(
        ["--documents", "2", "--chunks", "4"], _env(**{variable: _malformed(kind)})
    )

    captured = capsys.readouterr()
    shown = captured.out + captured.err
    assert code == 1
    assert no_connection == []
    assert captured.err == f"error: {variable} is not a valid database URL.\n"
    assert not any(piece in shown for piece in PIECES)
    assert "db-a" not in shown


def test_redact_survives_a_malformed_url_and_hides_the_other_urls() -> None:
    other = uuid4().hex
    env = _env(
        **{
            gvd.VOLUME_URL_VAR: _malformed("at sign and colon in the password"),
            gvd.DATABASE_URL_VAR: f"postgresql+psycopg://o:{other}@db-a/easyoptics",
        }
    )
    message = f"failed: {env[gvd.VOLUME_URL_VAR]} and {other}"

    redacted = gvd._redact(message, env)

    assert redacted == "failed: *** and ***"


def test_check_target_accepts_a_distinct_volume_database() -> None:
    assert gvd.check_target(_env()) == VOLUME_URL


def test_check_target_without_test_url_still_protects_the_real_database() -> None:
    env = _env(
        **{
            gvd.TEST_DATABASE_URL_VAR: None,
            gvd.DATABASE_URL_VAR: "postgresql://o:p@h1/real_volume",
            gvd.VOLUME_URL_VAR: "postgresql://o:p@h2/real_volume",
        }
    )
    with pytest.raises(gvd.VolumeError):
        gvd.check_target(env)


def test_error_message_does_not_contain_the_connection_url() -> None:
    env = _env(
        **{
            gvd.VOLUME_URL_VAR: VOLUME_URL.replace("easyoptics_volume", "easyoptics"),
        }
    )
    with pytest.raises(gvd.VolumeError) as error:
        gvd.check_target(env)
    assert PASSWORD not in str(error.value)
    assert "db-a" not in str(error.value)


def test_unexpected_error_is_redacted(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def connect(*args: object, **kwargs: object) -> None:
        raise RuntimeError(f"could not connect to {VOLUME_URL} with {PASSWORD}")

    monkeypatch.setattr(psycopg, "connect", connect)

    code = gvd.main(["--documents", "2", "--chunks", "4"], _env())

    captured = capsys.readouterr()
    assert code == 1
    assert "error: RuntimeError" in captured.err
    assert PASSWORD not in captured.out + captured.err
    assert VOLUME_URL not in captured.out + captured.err


@pytest.mark.parametrize(
    ("documents", "chunks"),
    [(0, 10), (-1, 10), (5, 0), (5, -3), (0, 0), (10, 9)],
)
def test_invalid_volume_is_rejected(
    documents: int,
    chunks: int,
    no_connection: list[str],
    capsys: pytest.CaptureFixture[str],
) -> None:
    with pytest.raises(gvd.VolumeError):
        gvd.check_volume(documents, chunks)

    code = gvd.main(["--documents", str(documents), "--chunks", str(chunks)], _env())

    assert code == 1
    assert no_connection == []
    assert capsys.readouterr().err.startswith("error:")


def test_volume_equal_to_documents_is_valid() -> None:
    gvd.check_volume(5, 5)
    assert [plan.chunks for plan in gvd.plan_documents(1, 5, 5)] == [1] * 5


def test_defaults_are_the_nfr_volume() -> None:
    args = gvd.build_parser().parse_args([])
    assert (args.documents, args.chunks) == (1_000, 500_000)


def _dot(first: list[float], second: list[float]) -> float:
    return sum(a * b for a, b in zip(first, second, strict=True))


def mean(values: list[float]) -> float:
    return sum(values) / len(values)


def _generate(
    seed: int, documents: int, chunks: int
) -> tuple[
    list[gvd.DocumentPlan],
    list[list[gvd.ChunkSpec]],
    list[list[list[float]]],
]:
    plans = gvd.plan_documents(seed, documents, chunks)
    vocabulary = gvd.Vocabulary()
    corpus = gvd.corpus_direction(seed)
    specs = [gvd.document_chunks(seed, plan, vocabulary) for plan in plans]
    vectors = [
        list(
            gvd.document_vectors(
                seed, plan.index, [spec.section_index for spec in doc], corpus
            )
        )
        for plan, doc in zip(plans, specs, strict=True)
    ]
    return plans, specs, vectors


def test_data_is_reproducible_and_clustered() -> None:
    documents, chunks = 8, 320
    first = _generate(7, documents, chunks)
    second = _generate(7, documents, chunks)
    other_seed = _generate(8, documents, chunks)
    plans, specs, vectors = first

    # RF-08: same seed and volume, same texts and vectors.
    assert first == second
    assert first != other_seed

    # RF-06: uneven, exact total, no text over 1500 characters.
    counts = [plan.chunks for plan in plans]
    assert sum(counts) == chunks
    assert len(plans) == documents
    assert len(set(counts)) > 1
    assert all(count >= 1 for count in counts)
    assert [len(doc) for doc in specs] == counts
    contents = [spec.content for doc in specs for spec in doc]
    assert all(0 < len(text) <= gvd.MAX_CHUNK_CHARACTERS for text in contents)
    assert [spec.chunk_index for spec in specs[0]] == list(range(counts[0]))

    # RF-05: some chunks sit under a references heading, the rest do not.
    reference = re.compile(REFERENCE_HEADING_PATTERN, re.IGNORECASE)

    def under_references(spec: gvd.ChunkSpec) -> bool:
        return any(reference.match(heading) for heading in spec.section_path)

    flags = [under_references(spec) for doc in specs for spec in doc]
    assert any(flags)
    assert sum(flags) < len(flags)
    for plan, doc in zip(plans, specs, strict=True):
        assert sum(under_references(spec) for spec in doc) == plan.reference_chunks
        assert plan.reference_chunks < plan.chunks

    # RF-07: norm 1 and the similarity ordering section > document > corpus.
    assert all(
        len(vector) == gvd.EMBEDDING_DIMENSIONS for doc in vectors for vector in doc
    )
    assert all(
        math.isclose(math.sqrt(_dot(vector, vector)), 1.0, abs_tol=1e-9)
        for doc in vectors
        for vector in doc
    )
    same_section: list[float] = []
    same_document: list[float] = []
    other_document: list[float] = []
    for d, (doc_specs, doc_vectors) in enumerate(zip(specs, vectors, strict=True)):
        indexes = range(len(doc_vectors))
        for i in indexes:
            for j in range(i + 1, len(doc_vectors)):
                same = doc_specs[i].section_index == doc_specs[j].section_index
                similarity = _dot(doc_vectors[i], doc_vectors[j])
                (same_section if same else same_document).append(similarity)
        for other in vectors[d + 1 :]:
            other_document.extend(_dot(doc_vectors[0], vector) for vector in other[:5])
    assert same_section and same_document and other_document
    assert mean(same_section) > mean(same_document) > mean(other_document)
    assert mean(same_section) == pytest.approx(gvd.SIMILARITY_SAME_SECTION, abs=0.05)
    assert mean(same_document) == pytest.approx(gvd.SIMILARITY_SAME_DOCUMENT, abs=0.05)
    assert mean(other_document) == pytest.approx(
        gvd.SIMILARITY_OTHER_DOCUMENT, abs=0.05
    )


@pytest.mark.parametrize(
    ("documents", "chunks"), [(1, 1), (1, 50), (13, 13), (7, 1000)]
)
def test_plan_sums_exactly_to_the_total(documents: int, chunks: int) -> None:
    plans = gvd.plan_documents(5, documents, chunks)
    assert sum(plan.chunks for plan in plans) == chunks
    assert len(plans) == documents


def test_texts_come_from_the_invented_vocabulary() -> None:
    vocabulary = gvd.Vocabulary()
    words = set(vocabulary.words)
    assert len(words) == gvd.VOCABULARY_SIZE
    plan = gvd.plan_documents(2, 2, 40)[0]
    for spec in gvd.document_chunks(2, plan, vocabulary):
        *body, last = spec.content.split()
        assert set(body) <= words
        # The text is cut at its length, so the last word may be a prefix.
        assert any(word.startswith(last) for word in words)


class _FakeConnection:
    def __enter__(self) -> "_FakeConnection":
        return self

    def __exit__(self, *args: object) -> None:
        return None

    def commit(self) -> None:
        return None

    def execute(self, *args: object, **kwargs: object) -> None:
        return None


def test_counts_that_do_not_match_the_request_exit_with_one(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(psycopg, "connect", lambda *a, **k: _FakeConnection())
    monkeypatch.setattr(command, "upgrade", lambda *a, **k: None)
    monkeypatch.setattr(gvd, "require_empty_schema", lambda conn: None)
    monkeypatch.setattr(gvd, "load_data", lambda conn, seed, plans: None)
    monkeypatch.setattr(gvd, "read_counts", lambda conn: gvd.Counts(2, 3, 4, True))

    code = gvd.main(["--documents", "2", "--chunks", "4"], _env())

    captured = capsys.readouterr()
    assert code == 1
    assert "do not match" in captured.err
    assert PASSWORD not in captured.out + captured.err


def test_matching_counts_exit_with_zero(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(psycopg, "connect", lambda *a, **k: _FakeConnection())
    monkeypatch.setattr(command, "upgrade", lambda *a, **k: None)
    monkeypatch.setattr(gvd, "require_empty_schema", lambda conn: None)
    monkeypatch.setattr(gvd, "load_data", lambda conn, seed, plans: None)
    monkeypatch.setattr(gvd, "read_counts", lambda conn: gvd.Counts(2, 4, 4, True))

    assert gvd.main(["--documents", "2", "--chunks", "4"], _env()) == 0
    assert capsys.readouterr().err == ""
