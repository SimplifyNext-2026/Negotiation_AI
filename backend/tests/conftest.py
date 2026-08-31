import os
from pathlib import Path

import pytest

# Never allow the test suite to spend against a developer's real API key from .env.
os.environ["ANTHROPIC_API_KEY"] = ""

from backend.app.persistence.database import store


@pytest.fixture(scope="session", autouse=True)
def isolated_database(tmp_path_factory: pytest.TempPathFactory):
    database_path: Path = tmp_path_factory.mktemp("database") / "test.sqlite3"
    store.reconfigure(database_path)
    store.reset()
    yield database_path
    store.reset()
