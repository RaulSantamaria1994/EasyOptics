"""The query role cannot write; the ingestion role cannot change the schema.

SEC-004 and T-05: a manipulated query must not be able to modify data.
"""

from collections.abc import Iterator

import pytest
from alembic import command
from alembic.config import Config
from conftest import INGEST_PASSWORD_VAR, QUERY_PASSWORD_VAR, required_env
from psycopg.errors import InsufficientPrivilege
from sqlalchemy import Engine, create_engine, make_url, text
from sqlalchemy.exc import ProgrammingError
from sqlalchemy.pool import NullPool

pytestmark = pytest.mark.integration

QUERY_ROLE = "easyoptics_query"
INGEST_ROLE = "easyoptics_ingest"


@pytest.fixture
def migrated_database(alembic_config: Config, test_database_url: str) -> Iterator[str]:
    """Migrated test database with a probe table created by the owner.

    The owner creates the table after the migrations, like a future migration
    would, so the test also covers the default privileges.
    """
    command.upgrade(alembic_config, "head")
    owner = create_engine(test_database_url, poolclass=NullPool)
    with owner.begin() as connection:
        connection.execute(
            text(
                "CREATE TABLE role_probe ("
                " id integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,"
                " note text NOT NULL)"
            )
        )
        connection.execute(text("INSERT INTO role_probe (note) VALUES ('seed')"))
    try:
        yield test_database_url
    finally:
        with owner.begin() as connection:
            connection.execute(text("DROP TABLE IF EXISTS role_probe"))
        owner.dispose()
        command.downgrade(alembic_config, "base")


def engine_as(database_url: str, role: str, password_var: str) -> Engine:
    """Engine that logs in to the test database as one of the roles."""
    url = make_url(database_url).set(username=role, password=required_env(password_var))
    return create_engine(url, poolclass=NullPool)


@pytest.fixture
def query_engine(migrated_database: str) -> Iterator[Engine]:
    engine = engine_as(migrated_database, QUERY_ROLE, QUERY_PASSWORD_VAR)
    yield engine
    engine.dispose()


@pytest.fixture
def ingest_engine(migrated_database: str) -> Iterator[Engine]:
    engine = engine_as(migrated_database, INGEST_ROLE, INGEST_PASSWORD_VAR)
    yield engine
    engine.dispose()


def assert_denied(engine: Engine, statement: str) -> None:
    with pytest.raises(ProgrammingError) as error, engine.begin() as connection:
        connection.execute(text(statement))
    assert isinstance(error.value.orig, InsufficientPrivilege)


def test_query_role_can_read(query_engine: Engine) -> None:
    with query_engine.connect() as connection:
        notes = connection.execute(text("SELECT note FROM role_probe")).scalars()
        assert list(notes) == ["seed"]


@pytest.mark.parametrize(
    "statement",
    [
        "INSERT INTO role_probe (note) VALUES ('x')",
        "UPDATE role_probe SET note = 'x'",
        "DELETE FROM role_probe",
        "TRUNCATE role_probe",
        "CREATE TABLE intruder (id integer)",
        "CREATE TEMPORARY TABLE intruder (id integer)",
        "ALTER TABLE role_probe ADD COLUMN extra text",
        "DROP TABLE role_probe",
    ],
)
def test_query_role_cannot_write(query_engine: Engine, statement: str) -> None:
    assert_denied(query_engine, statement)


def test_ingest_role_can_write_rows(ingest_engine: Engine) -> None:
    with ingest_engine.begin() as connection:
        connection.execute(text("INSERT INTO role_probe (note) VALUES ('new')"))
        connection.execute(text("UPDATE role_probe SET note = 'changed'"))
        connection.execute(text("DELETE FROM role_probe WHERE note = 'changed'"))
        remaining = connection.execute(text("SELECT count(*) FROM role_probe"))
        assert remaining.scalar_one() == 0


@pytest.mark.parametrize(
    "statement",
    [
        "CREATE TABLE intruder (id integer)",
        "ALTER TABLE role_probe ADD COLUMN extra text",
        "DROP TABLE role_probe",
    ],
)
def test_ingest_role_cannot_change_schema(
    ingest_engine: Engine, statement: str
) -> None:
    assert_denied(ingest_engine, statement)


def test_roles_have_no_admin_attributes(migrated_database: str) -> None:
    owner = create_engine(migrated_database, poolclass=NullPool)
    with owner.connect() as connection:
        rows = connection.execute(
            text(
                "SELECT rolname FROM pg_roles"
                " WHERE rolname IN (:query, :ingest)"
                " AND rolcanlogin"
                " AND NOT (rolsuper OR rolcreatedb OR rolcreaterole"
                " OR rolreplication OR rolbypassrls)"
            ),
            {"query": QUERY_ROLE, "ingest": INGEST_ROLE},
        ).scalars()
        assert sorted(rows) == [INGEST_ROLE, QUERY_ROLE]
    owner.dispose()
