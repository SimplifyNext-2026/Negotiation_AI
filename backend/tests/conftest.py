import os
from pathlib import Path

import pytest

# Never allow the test suite to spend against developer credentials from .env.
os.environ["ANTHROPIC_API_KEY"] = ""
os.environ["DATABASE_PATH"] = ""
os.environ["MESSAGING_MODE"] = "simulator"
os.environ["WHATSAPP_ACCESS_TOKEN"] = ""
os.environ["WHATSAPP_PHONE_NUMBER_ID"] = ""
os.environ["WHATSAPP_GRAPH_API_VERSION"] = ""
os.environ["WHATSAPP_VERIFY_TOKEN"] = ""
os.environ["WHATSAPP_APP_SECRET"] = ""
os.environ["WHATSAPP_LIVE_TEST_MODE"] = "false"
os.environ["WHATSAPP_LIVE_TEST_LISTING_ID"] = ""
os.environ["WHATSAPP_LIVE_TEST_RECIPIENT"] = ""

from backend.app.persistence.database import store


@pytest.fixture(scope="session", autouse=True)
def isolated_database(tmp_path_factory: pytest.TempPathFactory):
    database_path: Path = tmp_path_factory.mktemp("database") / "test.sqlite3"
    store.reconfigure(database_path)
    store.reset()
    yield database_path
    store.reset()
