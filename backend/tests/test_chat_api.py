from fastapi.testclient import TestClient

from backend.app.main import app
from backend.app.persistence.database import store


client = TestClient(app)


def setup_function() -> None:
    store.reset()


def teardown_function() -> None:
    store.reset()


def test_chat_returns_missing_budget_prompt_and_typed_contract() -> None:
    response = client.post(
        "/api/chat",
        json={
            "session_id": "SESSION_001",
            "message": "Find rooms near Clementi above S$1,000",
        },
    )

    assert response.status_code == 200
    body = response.json()
    assert body["session_id"] == "SESSION_001"
    assert body["reply"] == (
        "The maximum monthly rent is missing. What is your upper budget?"
    )
    assert body["policy"]["rent"]["min_monthly"] == 1000
    assert body["policy"]["rent"]["max_monthly"] is None
    assert body["policy"]["needs_max_budget"] is True
    assert body["listings"] == []
    assert body["activity"] == [
        "Requirement parsed",
        "Maximum budget requested",
    ]


def test_chat_strips_request_values() -> None:
    response = client.post(
        "/api/chat",
        json={
            "session_id": "  SESSION_001  ",
            "message": "  Clementi under S$1,400  ",
        },
    )

    assert response.status_code == 200
    assert response.json()["session_id"] == "SESSION_001"


def test_chat_rejects_blank_session_or_message() -> None:
    blank_message = client.post(
        "/api/chat",
        json={"session_id": "SESSION_001", "message": "   "},
    )
    blank_session = client.post(
        "/api/chat",
        json={"session_id": "   ", "message": "Clementi under S$1,400"},
    )

    assert blank_message.status_code == 422
    assert blank_session.status_code == 422
