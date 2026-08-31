from fastapi.testclient import TestClient

from backend.app.main import app
from backend.app.persistence.database import store
from backend.app.domain.search_policy import UserSearchPolicy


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


def test_greeting_starts_a_conversation_without_searching() -> None:
    response = client.post(
        "/api/chat",
        json={"session_id": "SESSION_GREETING", "message": "Hi"},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["reply"] == (
        "Hi! Tell me your preferred area, monthly budget, and any living requirements."
    )
    assert body["listings"] == []
    assert body["activity"] == [
        "Greeting received",
        "Ready for rental requirements",
    ]
    assert "SESSION_GREETING" not in store.search_policies


def test_greeting_does_not_replace_or_reparse_an_existing_policy() -> None:
    existing = UserSearchPolicy.model_validate(
        {
            "rent": {"max_monthly": 3000},
            "room_type": "STUDIO",
            "hard_constraints": {"cooking_allowed": True},
            "preferences": {"visitors_allowed": True},
        }
    )
    store.search_policies["SESSION_EXISTING_GREETING"] = existing

    response = client.post(
        "/api/chat",
        json={"session_id": "SESSION_EXISTING_GREETING", "message": "Hello!"},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["reply"].startswith("Hi! Your current rental search is still active.")
    assert body["policy"] == existing.model_dump(mode="json")
    assert store.search_policies["SESSION_EXISTING_GREETING"] == existing


def test_chat_does_not_filter_without_a_maximum_budget() -> None:
    response = client.post(
        "/api/chat",
        json={
            "session_id": "SESSION_NO_BUDGET",
            "message": "Find a room near Clementi with cooking",
        },
    )

    assert response.status_code == 200
    body = response.json()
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


def test_chat_merges_followup_max_budget_into_session_policy() -> None:
    seed_response = client.post("/api/imports/seed")
    first = client.post(
        "/api/chat",
        json={
            "session_id": "SESSION_MULTI_TURN",
            "message": (
                "Find rooms near Clementi above S$1,000 with cooking and visitors"
            ),
        },
    )
    second = client.post(
        "/api/chat",
        json={"session_id": "SESSION_MULTI_TURN", "message": "S$1,400"},
    )

    assert seed_response.status_code == 200
    assert first.status_code == 200
    assert first.json()["listings"] == []
    assert first.json()["policy"]["needs_max_budget"] is True

    assert second.status_code == 200
    body = second.json()
    assert body["policy"]["rent"]["min_monthly"] == 1000
    assert body["policy"]["rent"]["max_monthly"] == 1400
    assert "Clementi" in body["policy"]["area"]["names"]
    assert body["policy"]["hard_constraints"]["cooking_allowed"] is True
    assert body["policy"]["preferences"]["visitors_allowed"] is True
    assert body["policy"]["needs_max_budget"] is False
    assert body["activity"][0] == "Approved CSV checked"
    assert body["listings"]
    assert all(
        1000 <= listing["monthly_rent"] <= 1400
        for listing in body["listings"]
    )
    assert store.search_policies["SESSION_MULTI_TURN"].rent.max_monthly == 1400


def test_chat_preserves_policy_when_lifestyle_preference_is_added_later() -> None:
    client.post(
        "/api/chat",
        json={
            "session_id": "SESSION_PREFERENCES",
            "message": "Clementi under S$1,400 with cooking",
        },
    )
    response = client.post(
        "/api/chat",
        json={"session_id": "SESSION_PREFERENCES", "message": "Visitors allowed"},
    )

    assert response.status_code == 200
    policy = response.json()["policy"]
    assert "Clementi" in policy["area"]["names"]
    assert policy["rent"]["max_monthly"] == 1400
    assert policy["hard_constraints"]["cooking_allowed"] is True
    assert policy["preferences"]["visitors_allowed"] is True


def test_chat_keeps_session_policies_isolated() -> None:
    client.post(
        "/api/chat",
        json={
            "session_id": "SESSION_A",
            "message": "Clementi above S$1,000 with cooking",
        },
    )
    response = client.post(
        "/api/chat",
        json={"session_id": "SESSION_B", "message": "West Coast under S$1,800"},
    )

    policy_b = response.json()["policy"]
    assert policy_b["rent"]["min_monthly"] is None
    assert policy_b["rent"]["max_monthly"] == 1800
    assert policy_b["hard_constraints"]["cooking_allowed"] is None
    assert store.search_policies["SESSION_A"].rent.min_monthly == 1000
    assert store.search_policies["SESSION_B"].rent.min_monthly is None


def test_store_reset_clears_session_policies() -> None:
    client.post(
        "/api/chat",
        json={"session_id": "SESSION_RESET", "message": "Clementi under S$1,400"},
    )

    assert "SESSION_RESET" in store.search_policies
    store.reset()
    assert store.search_policies == {}


def test_chat_merges_area_then_maximum_budget() -> None:
    first = client.post(
        "/api/chat",
        json={"session_id": "SESSION_SPLIT", "message": "Looking in Clementi"},
    )
    second = client.post(
        "/api/chat",
        json={"session_id": "SESSION_SPLIT", "message": "Budget under S$1,500"},
    )
    assert first.json()["policy"]["needs_max_budget"] is True
    policy = second.json()["policy"]
    assert "Clementi" in policy["area"]["names"]
    assert policy["rent"]["max_monthly"] == 1500
    assert policy["needs_max_budget"] is False


def test_chat_requests_clarification_for_contradictory_range() -> None:
    response = client.post(
        "/api/chat",
        json={
            "session_id": "SESSION_CONTRADICTION",
            "message": "above S$1,800 and under S$1,200",
        },
    )
    body = response.json()
    assert response.status_code == 200
    assert body["listings"] == []
    assert body["policy"]["warnings"]
    assert body["activity"] == [
        "Requirement parsed",
        "Rent range clarification requested",
    ]
