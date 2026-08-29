from fastapi.testclient import TestClient

from backend.app.adapters.messaging.base import (
    DeliveryResult,
    MessagingAdapter,
    MessagingSendError,
)
from backend.app.config import settings
from backend.app.main import app
from backend.app.orchestrator import start_outreach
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
    assert body["failed"] == []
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
    assert body["failed"] == []
    assert body["no_consent"] == ["CSV_001"]
    assert body["waiting"] == ["CSV_002"]

    no_consent_card = client.get("/api/listings/CSV_001").json()
    waiting_card = client.get("/api/listings/CSV_002").json()
    assert no_consent_card["status_label"] == "No consent"
    assert "No consent" in no_consent_card["filter_tags"]
    assert waiting_card["status_label"] == "Waiting for reply"


def test_whatsapp_cloud_mode_returns_clear_error_when_credentials_are_missing(
    monkeypatch,
) -> None:
    monkeypatch.setattr(settings, "messaging_mode", "whatsapp_cloud")
    monkeypatch.setattr(settings, "whatsapp_access_token", None)
    monkeypatch.setattr(settings, "whatsapp_phone_number_id", None)
    monkeypatch.setattr(settings, "whatsapp_graph_api_version", None)

    response = client.post(
        "/api/outreach/start",
        json={
            "session_id": "SESSION_001",
            "listing_ids": ["CSV_001"],
            "channel": "WHATSAPP",
        },
    )

    assert response.status_code == 503
    assert response.json()["detail"] == (
        "WhatsApp Cloud messaging requires: WHATSAPP_ACCESS_TOKEN, "
        "WHATSAPP_PHONE_NUMBER_ID, WHATSAPP_GRAPH_API_VERSION"
    )


class RecordingAdapter(MessagingAdapter):
    channel = "WHATSAPP_CLOUD"

    def __init__(self, failing_phone: str | None = None) -> None:
        self.failing_phone = failing_phone
        self.calls: list[tuple[str, str]] = []

    def send_message(self, contact_phone: str, message: str) -> DeliveryResult:
        self.calls.append((contact_phone, message))
        if contact_phone == self.failing_phone:
            raise MessagingSendError(
                "WhatsApp Cloud API request timed out",
                code="provider_timeout",
            )
        return DeliveryResult(
            message_id=f"wamid.{contact_phone[-4:]}",
            status="ACCEPTED",
            channel=self.channel,
            body=message,
        )


def test_real_adapter_is_never_called_without_consent() -> None:
    assert client.post("/api/imports/seed").status_code == 200
    contact = store.contacts["CSV_001"]
    del store.consents[contact.contact_id]
    adapter = RecordingAdapter()

    result = start_outreach(["CSV_001"], "SESSION_001", messaging=adapter)

    assert adapter.calls == []
    assert result["no_consent"] == ["CSV_001"]
    assert result["sent"] == []
    assert result["failed"] == []


def test_provider_failure_marks_listing_failed_and_continues_batch() -> None:
    assert client.post("/api/imports/seed").status_code == 200
    failing_phone = store.contacts["CSV_001"].phone
    adapter = RecordingAdapter(failing_phone=failing_phone)

    result = start_outreach(
        ["CSV_001", "CSV_002"],
        "SESSION_001",
        messaging=adapter,
    )

    assert [item["listing_id"] for item in result["failed"]] == ["CSV_001"]
    assert result["failed"][0]["error_code"] == "provider_timeout"
    assert [item["listing_id"] for item in result["sent"]] == ["CSV_002"]
    assert result["waiting"] == ["CSV_002"]
    assert store.outreach["CSV_001"].status.value == "FAILED"
    failed_message = store.messages["CSV_001"][-1]
    assert failed_message.message_id is None
    assert failed_message.delivery_status == "FAILED"
    assert failed_message.channel == "WHATSAPP_CLOUD"
    successful_message = store.messages["CSV_002"][-1]
    assert successful_message.message_id is not None
    assert successful_message.delivery_status == "ACCEPTED"
