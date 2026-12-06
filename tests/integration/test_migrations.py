import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text
from sqlalchemy.pool import NullPool

pytestmark = pytest.mark.integration


def vector_installed(url: str) -> bool:
    engine = create_engine(url, poolclass=NullPool)
    with engine.connect() as connection:
        count = connection.execute(
            text("SELECT count(*) FROM pg_extension WHERE extname = 'vector'")
        ).scalar_one()
    engine.dispose()
    return bool(count == 1)


def test_migrations_upgrade_and_downgrade(
    alembic_config: Config, test_database_url: str
) -> None:
    command.upgrade(alembic_config, "head")
    assert vector_installed(test_database_url)

    command.downgrade(alembic_config, "base")
    assert not vector_installed(test_database_url)

    command.upgrade(alembic_config, "head")
    assert vector_installed(test_database_url)

    command.downgrade(alembic_config, "base")
