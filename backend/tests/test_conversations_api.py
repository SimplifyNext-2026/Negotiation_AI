from fastapi.testclient import TestClient

from backend.app.main import app
from backend.app.persistence.database import store


client = TestClient(app)


def setup_function() -> None:
    store.reset()


def teardown_function() -> None:
    store.reset()


def test_existing_listing_without_messages_returns_empty_conversation() -> None:
    assert client.post("/api/imports/seed").status_code == 200
    response = client.get("/api/listings/CSV_001/conversation")
    assert response.status_code == 200
    assert response.json() == []


def test_unknown_listing_conversation_returns_404() -> None:
    response = client.get("/api/listings/MISSING/conversation")
    assert response.status_code == 404
    assert response.json()["detail"] == "Listing not found"


def test_outbound_and_inbound_messages_are_normalized_and_linked_to_facts() -> None:
    assert client.post("/api/imports/seed").status_code == 200
    outreach = client.post(
        "/api/outreach/start",
        json={
            "session_id": "SESSION_001",
            "listing_ids": ["CSV_001"],
            "channel": "SIMULATOR",
        },
    )
    assert outreach.status_code == 200
    simulator_delivery = outreach.json()["sent"][0]["delivery"]

    reply = client.post(
        "/api/outreach/demo-reply",
        json={
            "listing_id": "CSV_001",
            "message_id": "MSG_CONVERSATION_001",
            "text": "Cooking is allowed. Utilities are around $80.",
        },
    )
    assert reply.status_code == 200

    response = client.get("/api/listings/CSV_001/conversation")
    assert response.status_code == 200
    outbound, inbound = response.json()
    assert outbound["sender"] == "Agent"
    assert outbound["direction"] == "outbound"
    assert outbound["message_id"] == simulator_delivery["message_id"]
    assert outbound["channel"] == simulator_delivery["channel"]
    assert outbound["created_at"] is not None
    assert inbound["sender"] == "Contact"
    assert inbound["direction"] == "inbound"
    assert inbound["message_id"] == "MSG_CONVERSATION_001"
    assert inbound["created_at"] is not None

    facts = client.get("/api/listings/CSV_001/facts").json()
    linked_fact_ids = {
        fact["fact_id"]
        for fact in facts
        if fact["source_message_id"] == inbound["message_id"]
    }
    assert linked_fact_ids
    assert set(inbound["source_fact_ids"]) == linked_fact_ids


def test_prepared_follow_up_uses_normalized_conversation_contract() -> None:
    assert client.post("/api/imports/seed").status_code == 200
    assert client.post(
        "/api/outreach/demo-reply",
        json={
            "listing_id": "CSV_002",
            "message_id": "MSG_NEEDS_FOLLOW_UP",
            "text": "Visitors depend on approval.",
        },
    ).status_code == 200

    follow_up = client.post("/api/listings/CSV_002/follow-ups", json={})
    assert follow_up.status_code == 200
    response = client.get("/api/listings/CSV_002/conversation")
    assert response.status_code == 200
    prepared = response.json()[-1]
    assert prepared["sender"] == "Agent"
    assert prepared["direction"] == "outbound"
    assert prepared["message_type"] == "FOLLOW_UP"
    assert prepared["message_id"].startswith("DRAFT_")
    assert prepared["listing_id"] == "CSV_002"
    assert prepared["conversation_id"] == "CSV_002"
    assert prepared["contact_id"] == store.contacts["CSV_002"].contact_id
    assert prepared["channel"] is None
    assert prepared["created_at"] is not None
