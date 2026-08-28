from fastapi.testclient import TestClient

from backend.app.main import app
from backend.app.persistence.database import store


client = TestClient(app)


def setup_function() -> None:
    store.reset()


def teardown_function() -> None:
    store.reset()


def test_apply_demo_replies_updates_facts_and_card_states_deterministically() -> None:
    assert client.post("/api/imports/seed").status_code == 200
    assert client.post(
        "/api/outreach/start",
        json={
            "session_id": "SESSION_001",
            "listing_ids": ["CSV_001", "CSV_002", "CSV_003"],
            "channel": "WHATSAPP",
        },
    ).status_code == 200

    first = client.post("/api/outreach/demo-replies/apply")
    second = client.post("/api/outreach/demo-replies/apply")

    assert first.status_code == 200
    assert second.status_code == 200
    first_body = first.json()
    second_body = second.json()
    assert first_body["applied_count"] == 3
    assert first_body["applied"] == ["CSV_001", "CSV_002", "CSV_003"]
    assert first_body["follow_up_required"] == ["CSV_002", "CSV_003"]
    assert second_body["applied"] == first_body["applied"]

    facts = client.get("/api/listings/CSV_001/facts").json()
    facts_after_second_apply = client.get("/api/listings/CSV_001/facts").json()
    assert len(facts_after_second_apply) == len(facts)
    assert {fact["field"] for fact in facts} >= {
        "COOKING_ALLOWED",
        "VISITORS_ALLOWED",
        "UTILITY_FEE",
        "DEPOSIT_AMOUNT",
        "ADDITIONAL_PHOTO_STATUS",
    }
    csv_002_facts = client.get("/api/listings/CSV_002/facts").json()
    assert any(fact["needs_follow_up"] for fact in csv_002_facts)

    card = client.get("/api/listings/CSV_001").json()
    assert card["answer_progress"] > 1
    assert card["status_label"] == "Information complete"

    follow_up_card = client.get("/api/listings/CSV_002").json()
    assert follow_up_card["status_label"] == "Needs user review"
    assert "Needs user review" in follow_up_card["filter_tags"]


def test_non_ambiguous_partial_reply_updates_card_to_partial_state() -> None:
    client.post("/api/imports/seed")
    client.post(
        "/api/outreach/demo-reply",
        json={
            "listing_id": "CSV_004",
            "message_id": "MSG_PARTIAL",
            "text": "Cooking allowed. Laundry twice a week.",
        },
    )

    card = client.get("/api/listings/CSV_004").json()

    assert card["status_label"] == "Partially confirmed"
    assert card["answer_progress"] > 1


def test_follow_up_endpoint_stores_generated_message_without_sending_whatsapp() -> None:
    client.post("/api/imports/seed")
    client.post(
        "/api/outreach/start",
        json={
            "session_id": "SESSION_001",
            "listing_ids": ["CSV_002"],
            "channel": "WHATSAPP",
        },
    )
    client.post("/api/outreach/demo-replies/apply")

    response = client.post("/api/listings/CSV_002/follow-ups", json={})

    assert response.status_code == 200
    body = response.json()
    assert body["listing_id"] == "CSV_002"
    assert body["follow_up_count"] >= 1
    assert body["message"]["type"] == "FOLLOW_UP"
    assert "utilities" in body["message"]["body"].casefold()
    assert "negot" not in body["message"]["body"].casefold()

    conversation = client.get("/api/listings/CSV_002/conversation").json()
    assert conversation[-1]["message_type"] == "FOLLOW_UP"


def test_ambiguous_reply_creates_follow_up_required_facts() -> None:
    client.post("/api/imports/seed")

    response = client.post(
        "/api/outreach/demo-reply",
        json={
            "listing_id": "CSV_002",
            "message_id": "MSG_AMBIGUOUS",
            "text": "Utilities are separate. Visitors depend on approval. Photos later.",
        },
    )

    assert response.status_code == 200
    facts = response.json()["facts"]
    follow_up_fields = {
        fact["field"]
        for fact in facts
        if fact["needs_follow_up"]
    }
    assert {
        "UTILITY_FEE",
        "VISITORS_ALLOWED",
        "ADDITIONAL_PHOTO_STATUS",
    } <= follow_up_fields
    utility = next(fact for fact in facts if fact["field"] == "UTILITY_FEE")
    assert utility["normalized_value"] == "USAGE_BASED"

    card = client.get("/api/listings/CSV_002").json()
    assert card["status_label"] == "Needs user review"


def test_deposit_fact_includes_amount_and_basis() -> None:
    client.post("/api/imports/seed")

    response = client.post(
        "/api/outreach/demo-reply",
        json={
            "listing_id": "CSV_001",
            "message_id": "MSG_DEPOSIT",
            "text": "Deposit is two months.",
        },
    )

    assert response.status_code == 200
    deposit = next(
        fact
        for fact in response.json()["facts"]
        if fact["field"] == "DEPOSIT_AMOUNT"
    )
    assert deposit["value"] == 2500
    assert deposit["normalized_value"] == "2 months x S$1250"
