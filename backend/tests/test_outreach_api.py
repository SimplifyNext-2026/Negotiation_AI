from fastapi.testclient import TestClient

from backend.app.main import app
from backend.app.persistence.database import store


client = TestClient(app)


def setup_function() -> None:
    store.reset()


def teardown_function() -> None:
    store.reset()


def test_start_outreach_sends_authorized_listings_and_updates_cards() -> None:
    assert client.post("/api/imports/seed").status_code == 200

    response = client.post(
        "/api/outreach/start",
        json={
            "session_id": "SESSION_001",
            "listing_ids": ["CSV_001", "CSV_002"],
            "channel": "WHATSAPP",
        },
    )

    assert response.status_code == 200
    body = response.json()
    assert [item["listing_id"] for item in body["sent"]] == ["CSV_001", "CSV_002"]
    assert body["blocked"] == []
    assert body["no_consent"] == []
    assert body["waiting"] == ["CSV_001", "CSV_002"]
    assert all(
        item["outreach"]["status"] == "WAITING_FOR_REPLY"
        for item in body["sent"]
    )
    assert all(
        "negot" not in item["delivery"]["body"].casefold()
        for item in body["sent"]
    )

    cards = client.get("/api/listings").json()
    contacted = {
        card["listing_id"]: card
        for card in cards
        if card["listing_id"] in {"CSV_001", "CSV_002"}
    }
    assert contacted["CSV_001"]["status_label"] == "Waiting for reply"
    assert contacted["CSV_002"]["status_label"] == "Waiting for reply"


def test_start_outreach_blocks_listing_without_authorized_consent() -> None:
    assert client.post("/api/imports/seed").status_code == 200
    contact = store.contacts["CSV_001"]
    del store.consents[contact.contact_id]

    response = client.post(
        "/api/outreach/start",
        json={
            "session_id": "SESSION_001",
            "listing_ids": ["CSV_001", "CSV_002", "MISSING"],
            "channel": "WHATSAPP",
        },
    )

    assert response.status_code == 200
    body = response.json()
    assert [item["listing_id"] for item in body["sent"]] == ["CSV_002"]
    assert body["blocked"] == ["MISSING"]
    assert body["no_consent"] == ["CSV_001"]
    assert body["waiting"] == ["CSV_002"]

    no_consent_card = client.get("/api/listings/CSV_001").json()
    waiting_card = client.get("/api/listings/CSV_002").json()
    assert no_consent_card["status_label"] == "No consent"
    assert "No consent" in no_consent_card["filter_tags"]
    assert waiting_card["status_label"] == "Waiting for reply"
