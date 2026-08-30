from fastapi.testclient import TestClient

from backend.app.api.dependencies import get_chat_requirement_agent
from backend.app.domain.search_policy import UserSearchPolicy
from backend.app.main import app
from backend.app.persistence.database import store


client = TestClient(app)


def setup_function() -> None:
    app.dependency_overrides.clear()
    store.reset()
    assert client.post("/api/imports/seed").status_code == 200


def teardown_function() -> None:
    app.dependency_overrides.clear()
    store.reset()


def test_room_type_is_an_actual_hard_filter() -> None:
    response = client.post(
        "/api/chat",
        json={
            "session_id": "ROOM_TYPE",
            "message": "I only want a studio in Clementi under S$2,000",
        },
    )

    assert response.status_code == 200
    listings = response.json()["listings"]
    assert listings
    assert {listing["room_type"] for listing in listings} == {"Studio"}


def test_response_asks_for_optional_missing_details_without_blocking_results() -> None:
    response = client.post(
        "/api/chat",
        json={"session_id": "CLARIFY", "message": "Clementi under S$1,400"},
    )

    body = response.json()
    assert body["listings"]
    assert "what should I use for move-in date, lease duration, room type?" in body["reply"]


def test_known_hard_constraint_conflicts_are_excluded_and_unknowns_are_disclosed() -> None:
    rejected = store.raw_rows["CSV_001"]
    rejected["cooking_allowed"] = "false"
    store.raw_rows["CSV_001"] = rejected
    confirmed = store.raw_rows["CSV_002"]
    confirmed["cooking_allowed"] = "true"
    store.raw_rows["CSV_002"] = confirmed

    response = client.post(
        "/api/chat",
        json={
            "session_id": "COOKING",
            "message": "Clementi under S$1,400 and cooking is required",
        },
    )

    body = response.json()
    ids = [listing["listing_id"] for listing in body["listings"]]
    assert "CSV_001" not in ids
    assert "CSV_002" in ids
    assert body["listings"][0]["cooking"] == "Allowed"
    assert "still need one or more facts verified" in body["reply"]
    assert any("Needs verification" in reason for item in body["listings"] for reason in item["reasons"])


def test_mrt_limit_and_move_in_date_filter_actual_results() -> None:
    response = client.post(
        "/api/chat",
        json={
            "session_id": "MRT_DATE",
            "message": (
                "Find a common room near Clementi under S$1,600, within 8 minutes "
                "of MRT, moving in 1 September 2026"
            ),
        },
    )

    assert response.status_code == 200
    listings = response.json()["listings"]
    assert listings
    assert all(listing["room_type"].casefold() == "common room" for listing in listings)
    assert all(listing["mrt_minutes"] <= 8 for listing in listings)


class StubNaturalLanguageAgent:
    def parse_search(self, text: str) -> UserSearchPolicy:
        assert "quiet creative district" in text
        return UserSearchPolicy.model_validate(
            {
                "area": {"names": ["Tiong Bahru"]},
                "rent": {"max_monthly": 2000},
                "room_type": "COMMON_ROOM",
            }
        )


def test_chat_uses_the_configured_natural_language_agent() -> None:
    app.dependency_overrides[get_chat_requirement_agent] = StubNaturalLanguageAgent

    response = client.post(
        "/api/chat",
        json={
            "session_id": "LLM_CONNECTED",
            "message": "Find me somewhere in that quiet creative district we discussed",
        },
    )

    assert response.status_code == 200
    body = response.json()
    assert body["policy"]["area"]["names"] == ["Tiong Bahru"]
    assert body["listings"]
    assert all("Tiong Bahru" in listing["address"] for listing in body["listings"])
    assert "Area: Tiong Bahru" in body["reply"]
