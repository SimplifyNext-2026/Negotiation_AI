from fastapi.testclient import TestClient

from backend.app.main import app
from backend.app.orchestrator import ingest_demo_reply
from backend.app.persistence.database import store


client = TestClient(app)


CARD_FIELDS = {
    "rank",
    "listing_id",
    "title",
    "source_url",
    "photo",
    "monthly_rent",
    "currency",
    "deposit_amount",
    "deposit_basis",
    "address",
    "nearest_mrt",
    "mrt_minutes",
    "room_type",
    "bathrooms",
    "cooking",
    "visitors",
    "utility",
    "laundry",
    "fridge",
    "shared_bathroom",
    "photos_status",
    "contact_name",
    "answer_progress",
    "answer_total",
    "last_updated",
    "status_label",
    "filter_tags",
    "score",
    "reasons",
}


def setup_function() -> None:
    store.reset()


def teardown_function() -> None:
    store.reset()


def test_listings_endpoint_returns_ranked_card_view_models() -> None:
    assert client.post("/api/imports/seed").status_code == 200

    response = client.get("/api/listings")

    assert response.status_code == 200
    cards = response.json()
    assert len(cards) == 50
    assert [card["rank"] for card in cards] == list(range(1, 51))
    assert set(cards[0]) == CARD_FIELDS

    csv_001 = next(card for card in cards if card["listing_id"] == "CSV_001")
    assert csv_001["monthly_rent"] == 1250
    assert csv_001["deposit_amount"] == 2500
    assert csv_001["monthly_rent"] != csv_001["deposit_amount"]
    assert csv_001["deposit_basis"] == "2 months"
    assert csv_001["room_type"] == "Common room"


def test_unknown_living_conditions_use_one_stable_placeholder() -> None:
    client.post("/api/imports/seed")

    response = client.get("/api/listings/CSV_001")

    assert response.status_code == 200
    card = response.json()
    unknown_fact_fields = [
        "cooking",
        "visitors",
        "utility",
        "laundry",
        "fridge",
        "shared_bathroom",
        "photos_status",
    ]
    assert {card[field] for field in unknown_fact_fields} == {"Unknown"}
    assert card["contact_name"] == "Amanda Lee"
    assert card["answer_progress"] == 1
    assert card["answer_total"] == 8


def test_chat_and_session_listings_share_the_same_card_contract() -> None:
    client.post("/api/imports/seed")

    chat_response = client.post(
        "/api/chat",
        json={
            "session_id": "SESSION_CARDS",
            "message": "Clementi under S$1,400 with cooking",
        },
    )
    listings_response = client.get(
        "/api/listings",
        params={"session_id": "SESSION_CARDS"},
    )

    assert chat_response.status_code == 200
    assert listings_response.status_code == 200
    chat_cards = chat_response.json()["listings"]
    session_cards = listings_response.json()
    assert chat_cards
    assert chat_cards == session_cards[:5]
    assert all(set(card) == CARD_FIELDS for card in chat_cards)
    assert all(card["status_label"] == "Matches" for card in session_cards)
    assert all("Matches" in card["filter_tags"] for card in session_cards)
    assert all(card["monthly_rent"] <= 1400 for card in session_cards)


def test_confirmed_facts_override_unknown_card_placeholders() -> None:
    client.post("/api/imports/seed")
    ingest_demo_reply(
        "CSV_001",
        "MESSAGE_001",
        "Cooking is allowed and visitors are fine before 10pm.",
    )

    card = client.get("/api/listings/CSV_001").json()

    assert card["cooking"] == "Allowed"
    assert card["visitors"] == "Before 10pm"
    assert card["answer_progress"] == 3


def test_unknown_or_incomplete_session_has_no_listing_cards() -> None:
    client.post("/api/imports/seed")
    client.post(
        "/api/chat",
        json={"session_id": "SESSION_INCOMPLETE", "message": "Clementi"},
    )

    unknown = client.get("/api/listings", params={"session_id": "MISSING"})
    incomplete = client.get(
        "/api/listings",
        params={"session_id": "SESSION_INCOMPLETE"},
    )

    assert unknown.status_code == 200
    assert unknown.json() == []
    assert incomplete.status_code == 200
    assert incomplete.json() == []
