from fastapi.testclient import TestClient

from backend.app.config import settings
from backend.app.main import app
from backend.app.persistence.database import store


client = TestClient(app)


def setup_function() -> None:
    store.reset()


def teardown_function() -> None:
    store.reset()


def test_demo_reset_restores_clean_seed_state(monkeypatch) -> None:
    monkeypatch.setattr(settings, "messaging_mode", "simulator")
    assert client.post("/api/imports/seed").status_code == 200
    assert client.post(
        "/api/chat",
        json={
            "session_id": "SESSION_RESET",
            "message": "Find rooms near Clementi under S$1,400",
        },
    ).status_code == 200
    assert client.post(
        "/api/outreach/start",
        json={
            "session_id": "SESSION_RESET",
            "listing_ids": ["CSV_001"],
            "channel": "WHATSAPP",
        },
    ).status_code == 200
    assert client.post("/api/outreach/demo-replies/apply").status_code == 200
    assert store.claim_webhook_message("MESSAGE_BEFORE_RESET") is True

    assert len(store.search_policies) == 1
    assert len(store.outreach) == 1
    assert len(store.messages) > 0
    assert len(store.facts) > 0

    response = client.post(
        "/api/imports/demo-reset",
        json={"apply_demo_replies": False},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["demo_only"] is True
    assert body["import_summary"]["listing_count"] == 50
    assert body["demo_replies"] is None
    assert len(store.listings) == 50
    assert len(store.contacts) == 50
    assert len(store.consents) == 50
    assert len(store.raw_rows) == 50
    assert len(store.facts) == 0
    assert len(store.outreach) == 0
    assert len(store.messages) == 0
    assert len(store.search_policies) == 0
    with store.connect() as connection:
        receipt_count = connection.execute(
            "SELECT COUNT(*) FROM webhook_receipts"
        ).fetchone()[0]
    assert receipt_count == 0

    initial_card = client.get("/api/listings/CSV_001").json()
    assert initial_card["status_label"] == "Validated"
    assert initial_card["answer_progress"] == 1


def test_demo_reset_can_optionally_apply_seeded_replies(monkeypatch) -> None:
    monkeypatch.setattr(settings, "messaging_mode", "simulator")

    response = client.post(
        "/api/imports/demo-reset",
        json={"apply_demo_replies": True},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["import_summary"]["listing_count"] == 50
    assert body["demo_replies"]["applied"] == ["CSV_001", "CSV_002", "CSV_003"]
    assert body["demo_replies"]["follow_up_required"] == ["CSV_002", "CSV_003"]
    assert len(store.messages) == 3
    assert len(store.facts) == 3


def test_demo_reset_is_rejected_outside_simulator_mode(monkeypatch) -> None:
    monkeypatch.setattr(settings, "messaging_mode", "whatsapp_cloud")

    response = client.post(
        "/api/imports/demo-reset",
        json={"apply_demo_replies": False},
    )

    assert response.status_code == 403
    assert response.json()["detail"] == "Demo reset is only available in simulator mode"
    assert len(store.listings) == 0
