import os
from pathlib import Path

import pytest

# Never allow the test suite to spend against developer credentials from .env.
os.environ["ANTHROPIC_API_KEY"] = ""
os.environ["DATABASE_PATH"] = ""
os.environ["SIMULATOR_RESPONSE_DELAY_MS"] = "0"

from backend.app.persistence.database import store


@pytest.fixture(scope="session", autouse=True)
def isolated_database(tmp_path_factory: pytest.TempPathFactory):
    database_path: Path = tmp_path_factory.mktemp("database") / "test.sqlite3"
    store.reconfigure(database_path)
    store.reset()
    yield database_path
    store.reset()
