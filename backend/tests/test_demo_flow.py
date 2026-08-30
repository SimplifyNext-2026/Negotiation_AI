from fastapi.testclient import TestClient

from backend.app.config import settings
from backend.app.main import app
from backend.app.persistence.database import store


client = TestClient(app)
SESSION_ID = "SESSION_DEMO_FLOW"


def setup_function() -> None:
    store.reset()


def teardown_function() -> None:
    store.reset()


def test_complete_seeded_demo_flow_updates_facts_conversation_and_card(
    monkeypatch,
) -> None:
    monkeypatch.setattr(settings, "messaging_mode", "simulator")
    imported = client.post("/api/imports/seed")

    assert imported.status_code == 200
    assert imported.json()["listing_count"] == 50
    initial_card = client.get("/api/listings/CSV_001").json()
    assert initial_card["answer_progress"] == 1

    missing_budget = client.post(
        "/api/chat",
        json={
            "session_id": SESSION_ID,
            "message": "Find rooms near Clementi above S$1,000",
        },
    )

    assert missing_budget.status_code == 200
    assert missing_budget.json()["policy"]["needs_max_budget"] is True
    assert missing_budget.json()["listings"] == []
    assert missing_budget.json()["reply"] == (
        "The maximum monthly rent is missing. What is your upper budget?"
    )

    completed_search = client.post(
        "/api/chat",
        json={"session_id": SESSION_ID, "message": "S$1,400"},
    )

    assert completed_search.status_code == 200
    search_body = completed_search.json()
    assert search_body["policy"]["needs_max_budget"] is False
    assert search_body["policy"]["rent"] == {
        "min_monthly": 1000,
        "max_monthly": 1400,
        "currency": "SGD",
    }
    assert search_body["listings"]

    filtered_cards = client.get(
        "/api/listings",
        params={"session_id": SESSION_ID},
    ).json()
    assert [card["listing_id"] for card in search_body["listings"]] == [
        card["listing_id"] for card in filtered_cards[:5]
    ]
    assert any(card["listing_id"] == "CSV_001" for card in filtered_cards)
    assert all(1000 <= card["monthly_rent"] <= 1400 for card in filtered_cards)
    assert all(
        "Clementi" in card["address"] or "Clementi" in card["nearest_mrt"]
        for card in filtered_cards
    )
    assert all("Matches" in card["filter_tags"] for card in filtered_cards)

    outreach = client.post(
        "/api/outreach/start",
        json={
            "session_id": SESSION_ID,
            "listing_ids": ["CSV_001"],
            "channel": "WHATSAPP",
        },
    )

    assert outreach.status_code == 200
    outreach_body = outreach.json()
    assert outreach_body["waiting"] == ["CSV_001"]
    assert outreach_body["failed"] == []
    assert outreach_body["no_consent"] == []
    waiting_card = client.get("/api/listings/CSV_001").json()
    assert waiting_card["status_label"] == "Waiting for reply"

    replies = client.post("/api/outreach/demo-replies/apply")

    assert replies.status_code == 200
    assert replies.json()["applied"] == ["CSV_001", "CSV_002", "CSV_003"]
    assert replies.json()["follow_up_required"] == ["CSV_002", "CSV_003"]

    facts = client.get("/api/listings/CSV_001/facts").json()
    assert {fact["field"] for fact in facts} >= {
        "COOKING_ALLOWED",
        "VISITORS_ALLOWED",
        "UTILITY_FEE",
        "LAUNDRY_FREQUENCY",
        "FRIDGE_USAGE",
        "SHARED_BATHROOM_COUNT",
        "DEPOSIT_AMOUNT",
        "ADDITIONAL_PHOTO_STATUS",
    }
    assert all(fact["needs_follow_up"] is False for fact in facts)

    conversation = client.get("/api/listings/CSV_001/conversation").json()
    assert [message["direction"] for message in conversation] == [
        "outbound",
        "inbound",
    ]
    assert conversation[0]["delivery_status"] == "SENT"
    assert conversation[1]["message_id"] == "MSG_001"

    completed_card = client.get("/api/listings/CSV_001").json()
    assert completed_card["status_label"] == "Information complete"
    assert completed_card["answer_progress"] == completed_card["answer_total"]
    assert completed_card["answer_progress"] > waiting_card["answer_progress"]
    assert "Information complete" in completed_card["filter_tags"]

    completed_session_card = next(
        card
        for card in client.get(
            "/api/listings",
            params={"session_id": SESSION_ID},
        ).json()
        if card["listing_id"] == "CSV_001"
    )
    assert completed_session_card["status_label"] == "Information complete"
