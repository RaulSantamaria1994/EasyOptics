"""Generate synthetic corpus data at the scale of NFR-003 and NFR-004 (#257).

Fills an empty PostgreSQL database with documents, chunks and embeddings so the
load tests of F9 can measure the retrieval at 1 000 documents and 500 000 chunks.
The database is named in EASYOPTICS_VOLUME_DATABASE_URL (no default) and must end
in `_volume`. The script never connects to the development or the test database,
never drops anything and never writes files.

Steps: check the target, connect, require an empty `public` schema, migrate to
the revision before the HNSW index, load the data with COPY, migrate to head (the
migration of #175 builds the index of the active model after the load) and run
`VACUUM (ANALYZE)`. Usage (docs/COMMANDS.md, "Datos de volumen"):

    uv run --env-file .env python scripts/generate_volume_data.py [--documents N]
        [--chunks N] [--seed N]

The vector and text parameters below come from a read-only measurement of the
real database, made on 2026-12-12 with `easyoptics_query`: 42 published documents
and 5 443 published chunks of the active model.
"""

import argparse
import bisect
import hashlib
import itertools
import math
import os
import random
import sys
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime
from pathlib import Path

import psycopg
from alembic import command
from alembic.config import Config
from sqlalchemy.engine import URL, make_url
from sqlalchemy.exc import ArgumentError

from easyoptics.bootstrap import QUERY_DB_ENV_VAR

VOLUME_URL_VAR = "EASYOPTICS_VOLUME_DATABASE_URL"
DATABASE_URL_VAR = "DATABASE_URL"
TEST_DATABASE_URL_VAR = "EASYOPTICS_TEST_DATABASE_URL"
VOLUME_SUFFIX = "_volume"

DEFAULT_DOCUMENTS = 1_000  # NFR-003
DEFAULT_CHUNKS = 500_000  # NFR-004
DEFAULT_SEED = 1

ALEMBIC_INI = Path(__file__).resolve().parents[1] / "alembic.ini"
# Revision before the HNSW index (c41f0e7a9b12): the data goes in first.
REVISION_BEFORE_INDEX = "a77fc8d4288c"
# P6 of #257: one process, 3 GB, only in the sessions of this script.
SESSION_OPTIONS = "-c maintenance_work_mem=3GB -c max_parallel_maintenance_workers=0"
INDEX_PREFIX = "ix_chunk_embedding_hnsw_model_"  # migration c41f0e7a9b12

# Parameters measured on 2026-12-12 in the real database (read only).
# Chunks per document: mean 129.6, standard deviation 105.4 (coefficient of
# variation 0.81), median 103.5, minimum 6, maximum 464. A log-normal with this
# sigma gives mean/median 1.29 against the measured 1.25.
CHUNKS_PER_DOCUMENT_SIGMA = 0.71
# Chunks per section: mean 3.54, median 2, p90 6, in 1 538 sections.
MEAN_CHUNKS_PER_SECTION = 3.54
# Share of chunks under a references heading: 31.8 % overall; per document, from
# 10 % to 43 %.
REFERENCE_SHARE_RANGE = (0.10, 0.43)
# Depth of the section path of the chunks, from 1 to 6 (counts 185, 1604, 2506,
# 897, 164, 46).
SECTION_DEPTH_WEIGHTS = (185, 1604, 2506, 897, 164, 46)
# Characters per chunk: (cumulative share, length) at min, p10, p25, p50, p75,
# p90 and max. The limit of 1500 is the ADR 0002 maximum.
MAX_CHUNK_CHARACTERS = 1500
LENGTH_QUANTILES = (
    (0.0, 6),
    (0.10, 587),
    (0.25, 1320),
    (0.50, 1461),
    (0.75, 1482),
    (0.90, 1493),
    (1.0, MAX_CHUNK_CHARACTERS),
)
# Pages: the longest document has 464 chunks on 103 pages; the mean span of a
# chunk is 0.19 pages, 2 at most.
CHUNKS_PER_PAGE = 4.5
SHARE_OF_CHUNKS_ACROSS_PAGES = 0.19

# Mean cosine similarity between the vectors of the active model (1 024
# dimensions, norm 1), taken in pairs: 76 568 of the same section, 500 927 of the
# same document and another section, and 888 591 of different documents.
SIMILARITY_SAME_SECTION = 0.694
SIMILARITY_SAME_DOCUMENT = 0.587
SIMILARITY_OTHER_DOCUMENT = 0.547
# A vector is corpus + document + section + noise directions, all of norm 1. With
# weights w, two vectors that share the first k directions have a mean similarity
# of the sum of w^2 of those k directions (the directions are almost orthogonal
# in 1 024 dimensions). The weights follow from the three similarities above.
WEIGHT_CORPUS = math.sqrt(SIMILARITY_OTHER_DOCUMENT)
WEIGHT_DOCUMENT = math.sqrt(SIMILARITY_SAME_DOCUMENT - SIMILARITY_OTHER_DOCUMENT)
WEIGHT_SECTION = math.sqrt(SIMILARITY_SAME_SECTION - SIMILARITY_SAME_DOCUMENT)
WEIGHT_NOISE = math.sqrt(1.0 - SIMILARITY_SAME_SECTION)

EMBEDDING_DIMENSIONS = 1024
MODEL_PROVIDER = "synthetic"  # P5 of #257: never attributed to bge-m3
MODEL_NAME = "synthetic"
MODEL_VERSION = "1"
TS_CONFIG = "english"
LANGUAGE = "en"

VOCABULARY_SIZE = 4000
ZIPF_EXPONENT = 1.0
_ONSETS = ("b", "d", "f", "g", "k", "l", "m", "n", "p", "r", "s", "t", "v", "z")
_NUCLEI = ("a", "e", "i", "o", "u", "ar", "el", "in", "or", "um")
_CODAS = ("", "", "n", "s", "x", "l")

_PROGRESS_EVERY = 100


class VolumeError(Exception):
    """The request or the target is not valid; the message is safe to show."""


@dataclass(frozen=True, slots=True)
class DocumentPlan:
    """How many chunks a document has and how many sit under references."""

    index: int
    chunks: int
    reference_chunks: int


@dataclass(frozen=True, slots=True)
class ChunkSpec:
    """Text-side description of one chunk, without the embedding."""

    chunk_index: int
    section_path: tuple[str, ...]
    page_start: int
    page_end: int
    content: str
    section_index: int


@dataclass(frozen=True, slots=True)
class Counts:
    """Rows read from the database after the load."""

    documents: int
    chunks: int
    embeddings: int
    index_present: bool


# --- Target checks ---------------------------------------------------------


def database_name(url_text: str, variable: str) -> str:
    """Return the database name of a URL without echoing the URL on failure."""
    try:
        url = make_url(url_text)
    except (ArgumentError, ValueError):
        raise VolumeError(f"{variable} is not a valid database URL.") from None
    if "@" in (url.host or ""):  # an unescaped "@" in the password
        raise VolumeError(f"{variable} is not a valid database URL.")
    if "dbname" in url.query:  # it would win over the name in the path
        raise VolumeError(f"{variable} must not have a 'dbname' parameter.")
    name = url.database
    if not name:
        raise VolumeError(f"{variable} has no database name.")
    return name


def check_volume(documents: int, chunks: int) -> None:
    """Reject a volume that cannot be generated (CB-01)."""
    if documents <= 0 or chunks <= 0:
        raise VolumeError("--documents and --chunks must be positive.")
    if chunks < documents:
        raise VolumeError("--chunks must be at least --documents.")


def check_target(env: Mapping[str, str]) -> str:
    """Return the volume URL, or raise if it could point at another database.

    Compares database names, not URLs: another host or user does not make the
    real or the test database a valid target (RF-03). Opens no connection.
    """
    volume_url = env.get(VOLUME_URL_VAR)
    if not volume_url:
        raise VolumeError(f"{VOLUME_URL_VAR} is not set.")
    development_url = env.get(DATABASE_URL_VAR)
    if not development_url:
        raise VolumeError(
            f"{DATABASE_URL_VAR} is not set; it is needed to refuse the real database."
        )
    name = database_name(volume_url, VOLUME_URL_VAR)
    if not name.endswith(VOLUME_SUFFIX):
        raise VolumeError(
            f"The database in {VOLUME_URL_VAR} must have a name ending in "
            f"{VOLUME_SUFFIX!r}."
        )
    protected = {DATABASE_URL_VAR: database_name(development_url, DATABASE_URL_VAR)}
    test_url = env.get(TEST_DATABASE_URL_VAR)
    if test_url:
        protected[TEST_DATABASE_URL_VAR] = database_name(
            test_url, TEST_DATABASE_URL_VAR
        )
    for variable, other in protected.items():
        if other.casefold() == name.casefold():
            raise VolumeError(
                f"The database in {VOLUME_URL_VAR} has the same name as the one "
                f"in {variable}."
            )
    return volume_url


# --- Generation: shape -----------------------------------------------------


def _rng(seed: int, *parts: object) -> random.Random:
    """Return a generator derived from the seed and the given parts."""
    # Reproducible test data, not security: the same seed must give the same data.
    return random.Random(":".join(str(part) for part in (seed, *parts)))  # nosec B311


def _allocate(total: int, weights: Sequence[float]) -> list[int]:
    """Split `total` in proportion to `weights` by the largest remainder."""
    scale = total / sum(weights)
    shares = [weight * scale for weight in weights]
    counts = [int(share) for share in shares]
    order = sorted(range(len(shares)), key=lambda i: (counts[i] - shares[i], i))
    for position in order[: total - sum(counts)]:
        counts[position] += 1
    return counts


def plan_documents(seed: int, documents: int, chunks: int) -> list[DocumentPlan]:
    """Spread `chunks` over `documents` unevenly; the sum is exact (RF-06)."""
    check_volume(documents, chunks)
    rng = _rng(seed, "plan")
    weights = [
        rng.lognormvariate(0.0, CHUNKS_PER_DOCUMENT_SIGMA) for _ in range(documents)
    ]
    extra = _allocate(chunks - documents, weights)
    low, high = REFERENCE_SHARE_RANGE
    plans = []
    for index, more in enumerate(extra):
        count = 1 + more
        share = rng.uniform(low, high)
        references = min(round(share * count), count - 1)
        plans.append(DocumentPlan(index, count, references))
    return plans


class Vocabulary:
    """Invented words with a Zipf-like frequency, the same for every seed."""

    def __init__(self) -> None:
        """Build the words and the cumulative weights used to draw them."""
        # Reproducible test data, not security: the vocabulary is always the same.
        rng = random.Random("easyoptics-volume-vocabulary")  # nosec B311
        words: dict[str, None] = {}
        while len(words) < VOCABULARY_SIZE:
            syllables = rng.choices(range(3), weights=(2, 4, 2))[0] + 1
            word = "".join(
                rng.choice(_ONSETS) + rng.choice(_NUCLEI) + rng.choice(_CODAS)
                for _ in range(syllables)
            )
            if len(word) >= 3:
                words[word] = None
        self.words = tuple(words)
        self.cumulative = tuple(
            itertools.accumulate(
                1.0 / (rank + 1) ** ZIPF_EXPONENT for rank in range(len(self.words))
            )
        )

    def draw(self, rng: random.Random, count: int) -> list[str]:
        """Draw `count` words."""
        return rng.choices(self.words, cum_weights=self.cumulative, k=count)


def _chunk_length(rng: random.Random) -> int:
    """Draw a text length from the measured quantiles, at most 1500."""
    share = rng.random()
    shares = [point[0] for point in LENGTH_QUANTILES]
    upper = min(max(bisect.bisect_right(shares, share), 1), len(shares) - 1)
    (low_share, low), (high_share, high) = LENGTH_QUANTILES[upper - 1 : upper + 1]
    fraction = (share - low_share) / (high_share - low_share)
    return int(low + fraction * (high - low))


def _chunk_text(rng: random.Random, vocabulary: Vocabulary) -> str:
    """Write a text of a measured length from the invented vocabulary."""
    length = _chunk_length(rng)
    words = vocabulary.draw(rng, length // 4 + 2)
    text = " ".join(words)[: length + 1]
    if len(text) > length:
        text = (
            text[:length].rsplit(" ", 1)[0] if " " in text[:length] else text[:length]
        )
    return text or words[0][:length]


def _section_sizes(rng: random.Random, chunks: int) -> Iterator[int]:
    """Yield section sizes, geometric with the measured mean, summing to `chunks`."""
    stop = 1.0 / MEAN_CHUNKS_PER_SECTION
    remaining = chunks
    while remaining > 0:
        size = 1
        while size < remaining and rng.random() >= stop:
            size += 1
        yield size
        remaining -= size


def _heading(rng: random.Random, vocabulary: Vocabulary, number: int) -> str:
    """Return a heading that cannot be read as a references heading."""
    first, second = vocabulary.draw(rng, 2)
    return f"{number}. {first} {second}"


def document_chunks(
    seed: int, plan: DocumentPlan, vocabulary: Vocabulary
) -> list[ChunkSpec]:
    """Return the text, sections and pages of one document, from the seed.

    The last chunks sit under a references heading, which the retrieval of the API
    discards. Each document has its own generator, so it does not depend on the
    others (RF-08).
    """
    rng = _rng(seed, "text", plan.index)
    body = plan.chunks - plan.reference_chunks
    depth_choices = range(1, len(SECTION_DEPTH_WEIGHTS) + 1)
    path: tuple[str, ...] = ()
    sections: list[tuple[tuple[str, ...], int]] = []
    for number, size in enumerate(_section_sizes(rng, body), start=1):
        depth = rng.choices(depth_choices, weights=SECTION_DEPTH_WEIGHTS)[0]
        depth = min(depth, len(path) + 1)
        path = (*path[: depth - 1], _heading(rng, vocabulary, number))
        sections.append((path, size))
    if plan.reference_chunks:
        label = (
            "References" if rng.random() < 0.5 else f"{len(sections) + 1}. References"
        )
        sections.append(((label,), plan.reference_chunks))

    specs: list[ChunkSpec] = []
    for section_index, (section_path, size) in enumerate(sections):
        for _ in range(size):
            index = len(specs)
            page = 1 + int(index / CHUNKS_PER_PAGE)
            across = rng.random() < SHARE_OF_CHUNKS_ACROSS_PAGES
            specs.append(
                ChunkSpec(
                    chunk_index=index,
                    section_path=section_path,
                    page_start=page,
                    page_end=page + int(across),
                    content=_chunk_text(rng, vocabulary),
                    section_index=section_index,
                )
            )
    return specs


# --- Generation: vectors ---------------------------------------------------


def _unit_vector(rng: random.Random) -> list[float]:
    """Return a random direction of norm 1."""
    values = [rng.gauss(0.0, 1.0) for _ in range(EMBEDDING_DIMENSIONS)]
    norm = math.hypot(*values)
    return [value / norm for value in values]


def _scaled_sum(
    first: Sequence[float], second: Sequence[float], weight: float
) -> list[float]:
    return [a + weight * b for a, b in zip(first, second, strict=True)]


def corpus_direction(seed: int) -> list[float]:
    """Return the direction shared by every vector of the corpus."""
    return _unit_vector(_rng(seed, "corpus"))


def document_vectors(
    seed: int, document_index: int, sections: Sequence[int], corpus: Sequence[float]
) -> Iterator[list[float]]:
    """Yield one vector of norm 1 per chunk, given the section of each chunk.

    Corpus, document, section and noise directions, weighted as measured. The
    vectors of one section are closer than those of one document, and these are
    closer than those of different documents (RF-07).
    """
    rng = _rng(seed, "vectors", document_index)
    document = _scaled_sum(
        [WEIGHT_CORPUS * value for value in corpus],
        _unit_vector(rng),
        WEIGHT_DOCUMENT,
    )
    section_index = -1
    section_base: list[float] = []
    for section in sections:
        if section != section_index:
            section_index = section
            section_base = _scaled_sum(document, _unit_vector(rng), WEIGHT_SECTION)
        noise = _unit_vector(rng)
        vector = _scaled_sum(section_base, noise, WEIGHT_NOISE)
        norm = math.hypot(*vector)
        yield [value / norm for value in vector]


def format_vector(vector: Sequence[float]) -> str:
    """Format a vector as a pgvector literal."""
    return "[" + ",".join(format(value, ".7g") for value in vector) + "]"


def chunk_hash(content: str) -> str:
    """Return the SHA-256 of a chunk text, as the ingestion does."""
    return hashlib.sha256(content.encode("utf-8")).hexdigest()


# --- Database --------------------------------------------------------------


def _owner_url(volume_url: str) -> URL:
    return make_url(volume_url)


def _conninfo(url: URL) -> str:
    return url.set(drivername="postgresql").render_as_string(hide_password=False)


def _alembic_config(url: URL) -> Config:
    session_url = url.update_query_dict({"options": SESSION_OPTIONS})
    config = Config(str(ALEMBIC_INI))
    config.set_main_option("script_location", str(ALEMBIC_INI.parent / "migrations"))
    config.set_main_option(
        "sqlalchemy.url",
        session_url.render_as_string(hide_password=False).replace("%", "%%"),
    )
    return config


def require_empty_schema(conn: psycopg.Connection[tuple[object, ...]]) -> None:
    """Stop if `public` has tables: the database was loaded or is in use (RF-04)."""
    row = conn.execute(
        "SELECT count(*) FROM pg_catalog.pg_tables WHERE schemaname = 'public'"
    ).fetchone()
    if row is None or row[0] != 0:
        raise VolumeError(
            "The schema 'public' of the volume database already has tables. Drop "
            "and create the database again (docs/COMMANDS.md, 'Datos de volumen')."
        )


def _load_sources_and_versions(
    conn: psycopg.Connection[tuple[object, ...]],
    seed: int,
    plans: Sequence[DocumentPlan],
    now: datetime,
) -> None:
    today = now.date()
    source_columns = (
        "id, kind, title, holder, url, license, license_url, license_checked_at, "
        "tdm_reservation, tdm_checked_at, non_commercial, language, sha256, "
        "downloaded_at"
    )
    version_columns = (
        "id, source_id, sha256, language, status, validated_at, reviewed_at, "
        "published_at"
    )
    with conn.cursor() as cur:
        with cur.copy(f"COPY source ({source_columns}) FROM STDIN") as copy:
            for plan in plans:
                digest = hashlib.sha256(f"{seed}:{plan.index}".encode()).hexdigest()
                copy.write_row(_source_row(plan.index, digest, today))
        with cur.copy(f"COPY document_version ({version_columns}) FROM STDIN") as copy:
            for plan in plans:
                digest = hashlib.sha256(f"{seed}:{plan.index}".encode()).hexdigest()
                copy.write_row(
                    (
                        plan.index + 1,
                        source_id(plan.index),
                        digest,
                        LANGUAGE,
                        "published",
                        now,
                        now,
                        now,
                    )
                )


def _as_int(value: object) -> int:
    if not isinstance(value, int):
        raise VolumeError("The database returned an unexpected value.")
    return value


def source_id(document_index: int) -> str:
    """Return the id of the source of a document."""
    return f"volume-{document_index + 1:05d}"


def _source_row(index: int, digest: str, today: date) -> tuple[object, ...]:
    number = index + 1
    return (
        source_id(index),
        "guideline",
        f"Synthetic volume document {number}",
        "EasyOptics synthetic volume data",
        f"https://example.invalid/volume/{number}",
        "synthetic",
        "https://example.invalid/volume/license",
        today,
        "none",
        today,
        False,
        LANGUAGE,
        digest,
        today,
    )


def _register_model(
    conn: psycopg.Connection[tuple[object, ...]],
) -> int:
    row = conn.execute(
        "INSERT INTO embedding_model "
        "(provider, name, version, dimensions, status, activated_at) "
        "VALUES (%s, %s, %s, %s, 'active', now()) RETURNING id",
        (MODEL_PROVIDER, MODEL_NAME, MODEL_VERSION, EMBEDDING_DIMENSIONS),
    ).fetchone()
    if row is None:
        raise VolumeError("The embedding model could not be registered.")
    return _as_int(row[0])


_STAGING_SQL = """
CREATE TEMPORARY TABLE chunk_load (
    id bigint, document_version_id bigint, source_id text, stable_id text,
    chunk_index integer, section_path text[], page_start integer,
    page_end integer, content text, content_hash text
) ON COMMIT DROP
"""

_INSERT_CHUNKS_SQL = """
INSERT INTO chunk (
    id, document_version_id, source_id, status, stable_id, chunk_index,
    section_path, page_start, page_end, content, content_hash, search_vector
)
OVERRIDING SYSTEM VALUE
SELECT id, document_version_id, source_id, 'published', stable_id, chunk_index,
       section_path, page_start, page_end, content, content_hash,
       to_tsvector(CAST(%s AS regconfig), content)
FROM chunk_load
"""


def _load_document(
    conn: psycopg.Connection[tuple[object, ...]],
    seed: int,
    plan: DocumentPlan,
    vocabulary: Vocabulary,
    corpus: Sequence[float],
    model_id: int,
    first_chunk_id: int,
) -> int:
    """Load the chunks and embeddings of one document; return its chunk count."""
    specs = document_chunks(seed, plan, vocabulary)
    version_id = plan.index + 1
    src = source_id(plan.index)
    hashes = [chunk_hash(spec.content) for spec in specs]
    with conn.cursor() as cur:
        cur.execute("TRUNCATE chunk_load")
        with cur.copy("COPY chunk_load FROM STDIN") as copy:
            copy.set_types(
                [
                    "int8",
                    "int8",
                    "text",
                    "text",
                    "int4",
                    "text[]",
                    "int4",
                    "int4",
                    "text",
                    "text",
                ]
            )
            for spec, digest in zip(specs, hashes, strict=True):
                copy.write_row(
                    (
                        first_chunk_id + spec.chunk_index,
                        version_id,
                        src,
                        f"{src}:{spec.chunk_index}",
                        spec.chunk_index,
                        list(spec.section_path),
                        spec.page_start,
                        spec.page_end,
                        spec.content,
                        digest,
                    )
                )
        cur.execute(_INSERT_CHUNKS_SQL, (TS_CONFIG,))
        vectors = document_vectors(
            seed, plan.index, [spec.section_index for spec in specs], corpus
        )
        with cur.copy(
            "COPY chunk_embedding (chunk_id, embedding_model_id, embedding, "
            "content_hash) FROM STDIN"
        ) as copy:
            for spec, digest, vector in zip(specs, hashes, vectors, strict=True):
                copy.write_row(
                    (
                        first_chunk_id + spec.chunk_index,
                        model_id,
                        format_vector(vector),
                        digest,
                    )
                )
    return len(specs)


def load_data(
    conn: psycopg.Connection[tuple[object, ...]],
    seed: int,
    plans: Sequence[DocumentPlan],
) -> None:
    """Load every table in one transaction, document by document (RF-05)."""
    now = datetime.now(UTC)
    vocabulary = Vocabulary()
    corpus = corpus_direction(seed)
    with conn.transaction():
        _load_sources_and_versions(conn, seed, plans, now)
        model_id = _register_model(conn)
        conn.execute(_STAGING_SQL)
        next_chunk_id = 1
        for position, plan in enumerate(plans, start=1):
            next_chunk_id += _load_document(
                conn, seed, plan, vocabulary, corpus, model_id, next_chunk_id
            )
            if position % _PROGRESS_EVERY == 0 or position == len(plans):
                print(f"Loaded {position} of {len(plans)} documents.", flush=True)
        # COPY wrote the identity values: move the sequences past them.
        conn.execute(
            "SELECT setval(pg_get_serial_sequence('document_version', 'id'), "
            "(SELECT max(id) FROM document_version))"
        )
        conn.execute(
            "SELECT setval(pg_get_serial_sequence('chunk', 'id'), "
            "(SELECT max(id) FROM chunk))"
        )


def read_counts(conn: psycopg.Connection[tuple[object, ...]]) -> Counts:
    """Read the counts of the retrievable data and the index of the active model."""
    row = conn.execute(
        """
        SELECT
          (SELECT count(*) FROM document_version
            WHERE status = 'published' AND retired_at IS NULL),
          (SELECT count(*) FROM chunk
            WHERE status = 'published' AND retired_at IS NULL),
          (SELECT count(*) FROM chunk_embedding ce
             JOIN embedding_model m ON m.id = ce.embedding_model_id
            WHERE m.status = 'active'),
          EXISTS (SELECT 1 FROM pg_indexes
                   WHERE tablename = 'chunk_embedding' AND indexname LIKE %s)
        """,
        (f"{INDEX_PREFIX}%",),
    ).fetchone()
    if row is None:
        raise VolumeError("The counts could not be read.")
    return Counts(_as_int(row[0]), _as_int(row[1]), _as_int(row[2]), bool(row[3]))


def run(documents: int, chunks: int, seed: int, env: Mapping[str, str]) -> int:
    """Generate and load the data; return the exit code (RF-10)."""
    check_volume(documents, chunks)
    volume_url = check_target(env)
    url = _owner_url(volume_url)
    plans = plan_documents(seed, documents, chunks)
    with psycopg.connect(_conninfo(url)) as conn:
        require_empty_schema(conn)
        conn.commit()
        print("Migrating up to the revision before the HNSW index.", flush=True)
        command.upgrade(_alembic_config(url), REVISION_BEFORE_INDEX)
        load_data(conn, seed, plans)
    print("Migrating to head: this builds the HNSW index.", flush=True)
    command.upgrade(_alembic_config(url), "head")
    # A parallel VACUUM asks for more shared memory than the 64 MB of /dev/shm in
    # the container, so this session needs the same options as the index build.
    with psycopg.connect(
        _conninfo(url), autocommit=True, options=SESSION_OPTIONS
    ) as conn:
        conn.execute("VACUUM (ANALYZE)")
        counts = read_counts(conn)
    print(
        f"Documents: {counts.documents}. Chunks: {counts.chunks}. "
        f"Embeddings: {counts.embeddings}. HNSW index: "
        f"{'present' if counts.index_present else 'missing'}."
    )
    expected = (documents, chunks, chunks, True)
    found = (counts.documents, counts.chunks, counts.embeddings, counts.index_present)
    if found != expected:
        print("The counts do not match the request.", file=sys.stderr)
        return 1
    return 0


def redact(message: str, env: Mapping[str, str]) -> str:
    """Remove the URLs, their passwords and query-role secrets (RNF-02)."""
    secrets: list[str] = []
    for variable in (VOLUME_URL_VAR, DATABASE_URL_VAR, TEST_DATABASE_URL_VAR):
        url_text = env.get(variable)
        if not url_text:
            continue
        secrets.append(url_text)
        try:
            password = make_url(url_text).password
        except (ArgumentError, ValueError):
            password = None
        if password:
            secrets.append(password)
    query_password = env.get(QUERY_DB_ENV_VAR)
    if query_password:
        secrets.append(query_password)
    for secret in secrets:
        message = message.replace(secret, "***")
    return message


def _redact(message: str, env: Mapping[str, str]) -> str:
    """Backward-compatible alias for :func:`redact`."""
    return redact(message, env)


def build_parser() -> argparse.ArgumentParser:
    """Return the command-line parser."""
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--documents", type=int, default=DEFAULT_DOCUMENTS)
    parser.add_argument("--chunks", type=int, default=DEFAULT_CHUNKS)
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    return parser


def main(
    argv: Sequence[str] | None = None, env: Mapping[str, str] | None = None
) -> int:
    """Run the script; return the exit code."""
    environment = os.environ if env is None else env
    args = build_parser().parse_args(argv)
    try:
        return run(args.documents, args.chunks, args.seed, environment)
    except VolumeError as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    except Exception as error:
        print(
            f"error: {type(error).__name__}: {_redact(str(error), environment)}",
            file=sys.stderr,
        )
        return 1


if __name__ == "__main__":
    sys.exit(main())
