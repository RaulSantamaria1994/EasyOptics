import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text
from sqlalchemy.pool import NullPool

pytestmark = pytest.mark.integration


CORPUS_TABLES = (
    "chunk",
    "chunk_embedding",
    "document_version",
    "embedding_model",
    "source",
)


def vector_installed(url: str) -> bool:
    engine = create_engine(url, poolclass=NullPool)
    with engine.connect() as connection:
        count = connection.execute(
            text("SELECT count(*) FROM pg_extension WHERE extname = 'vector'")
        ).scalar_one()
    engine.dispose()
    return bool(count == 1)


def existing_tables(url: str) -> set[str]:
    engine = create_engine(url, poolclass=NullPool)
    with engine.connect() as connection:
        names = connection.execute(
            text(
                "SELECT tablename FROM pg_tables"
                " WHERE schemaname = 'public'"
                " AND tablename = ANY(:names)"
            ),
            {"names": list(CORPUS_TABLES)},
        ).scalars()
        result = set(names)
    engine.dispose()
    return result


def test_migrations_upgrade_and_downgrade(
    alembic_config: Config, test_database_url: str
) -> None:
    command.upgrade(alembic_config, "head")
    assert vector_installed(test_database_url)
    assert existing_tables(test_database_url) == set(CORPUS_TABLES)

    command.downgrade(alembic_config, "base")
    assert not vector_installed(test_database_url)
    assert existing_tables(test_database_url) == set()

    command.upgrade(alembic_config, "head")
    assert vector_installed(test_database_url)
    assert existing_tables(test_database_url) == set(CORPUS_TABLES)

    command.downgrade(alembic_config, "base")
    assert existing_tables(test_database_url) == set()
