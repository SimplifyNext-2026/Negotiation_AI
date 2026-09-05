import time
from concurrent.futures import ThreadPoolExecutor

from fastapi.testclient import TestClient

from backend.app.adapters.messaging.base import (
    DeliveryResult,
    MessagingAdapter,
    MessagingSendError,
)
import backend.app.orchestrator as orchestrator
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
            "channel": "SIMULATOR",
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
            "channel": "SIMULATOR",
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


class RecordingAdapter(MessagingAdapter):
    channel = "TEST"

    def __init__(self, failing_contact: str | None = None) -> None:
        self.failing_contact = failing_contact
        self.calls: list[tuple[str, str]] = []

    def receive_message(self, conversation_id):
        return None

    def send_message(self, conversation_id: str, contact_id: str, message: str) -> DeliveryResult:
        self.calls.append((contact_id, message))
        if contact_id == self.failing_contact:
            raise MessagingSendError(
                "Messaging send failed",
                code="provider_timeout",
            )
        return DeliveryResult(
            message_id=f"TEST_{contact_id[-4:]}",
            status="ACCEPTED",
            channel=self.channel,
            body=message,
        )


def test_adapter_is_never_called_without_consent() -> None:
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
    failing_contact = store.contacts["CSV_001"].contact_id
    adapter = RecordingAdapter(failing_contact=failing_contact)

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
    assert failed_message.channel == "TEST"
