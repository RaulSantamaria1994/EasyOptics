import os

import pytest

TEST_DATABASE_URL_VAR = "EASYOPTICS_TEST_DATABASE_URL"


@pytest.fixture
def test_database_url() -> str:
    """URL of a throwaway database; never the development one.

    Skipped locally when the variable is missing, but a failure in CI, so that a
    green CI run always means the database tests ran.
    """
    url = os.environ.get(TEST_DATABASE_URL_VAR)
    if url:
        return url
    if os.environ.get("CI") == "true":
        pytest.fail(f"{TEST_DATABASE_URL_VAR} must be set in CI.")
    pytest.skip(f"{TEST_DATABASE_URL_VAR} is not set.")
