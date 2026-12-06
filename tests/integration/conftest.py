import os
from pathlib import Path

import pytest
from alembic.config import Config

TEST_DATABASE_URL_VAR = "EASYOPTICS_TEST_DATABASE_URL"
QUERY_PASSWORD_VAR = "EASYOPTICS_QUERY_DB_PASSWORD"
INGEST_PASSWORD_VAR = "EASYOPTICS_INGEST_DB_PASSWORD"

ALEMBIC_INI = Path(__file__).resolve().parents[2] / "alembic.ini"


def required_env(name: str) -> str:
    """Return an environment variable the database tests need.

    Skipped locally when the variable is missing, but a failure in CI, so that a
    green CI run always means the database tests ran.
    """
    value = os.environ.get(name)
    if value:
        return value
    if os.environ.get("CI") == "true":
        pytest.fail(f"{name} must be set in CI.")
    pytest.skip(f"{name} is not set.")


@pytest.fixture
def test_database_url() -> str:
    """URL of a throwaway database; never the development one."""
    return required_env(TEST_DATABASE_URL_VAR)


@pytest.fixture
def alembic_config(test_database_url: str) -> Config:
    """Alembic configuration pointing at the test database."""
    config = Config(str(ALEMBIC_INI))
    config.set_main_option("sqlalchemy.url", test_database_url)
    return config
