import hashlib
import hmac
import json

import pytest
from fastapi.testclient import TestClient

import backend.app.orchestrator as orchestrator
from backend.app.config import settings
from backend.app.main import app
from backend.app.persistence.database import SQLiteStore, store
from backend.app.whatsapp.parser import parse_whatsapp_payload


client = TestClient(app)
APP_SECRET = "test-app-secret"
VERIFY_TOKEN = "test-verify-token"
PHONE_NUMBER_ID = "123456789"


@pytest.fixture(autouse=True)
def configured_webhook(monkeypatch):
    store.reset()
    monkeypatch.setattr(settings, "whatsapp_verify_token", VERIFY_TOKEN)
    monkeypatch.setattr(settings, "whatsapp_app_secret", APP_SECRET)
    monkeypatch.setattr(settings, "whatsapp_phone_number_id", PHONE_NUMBER_ID)
    yield
    store.reset()


def test_verification_challenge_requires_matching_token() -> None:
    response = client.get(
        "/webhooks/whatsapp",
        params={
            "hub.mode": "subscribe",
            "hub.verify_token": VERIFY_TOKEN,
            "hub.challenge": "challenge-123",
        },
    )
    rejected = client.get(
        "/webhooks/whatsapp",
        params={
            "hub.mode": "subscribe",
            "hub.verify_token": "wrong-token",
            "hub.challenge": "challenge-123",
        },
    )

    assert response.status_code == 200
    assert response.text == "challenge-123"
    assert rejected.status_code == 403


def test_verification_reports_missing_server_configuration(monkeypatch) -> None:
    monkeypatch.setattr(settings, "whatsapp_verify_token", None)

    response = client.get(
        "/webhooks/whatsapp",
        params={
            "hub.mode": "subscribe",
            "hub.verify_token": VERIFY_TOKEN,
            "hub.challenge": "challenge-123",
        },
    )

    assert response.status_code == 503
    assert response.json()["detail"] == "WHATSAPP_VERIFY_TOKEN is not configured"


def test_post_rejects_missing_or_invalid_signature_before_state_changes() -> None:
    assert client.post("/api/imports/seed").status_code == 200
    payload = _inbound_payload(message_id="wamid.INVALID_SIGNATURE")
    raw_body = _raw(payload)

    missing = client.post(
        "/webhooks/whatsapp",
        content=raw_body,
        headers={"Content-Type": "application/json"},
    )
    invalid = client.post(
        "/webhooks/whatsapp",
        content=raw_body,
        headers={
            "Content-Type": "application/json",
            "X-Hub-Signature-256": "sha256=invalid",
        },
    )

    assert missing.status_code == 403
    assert invalid.status_code == 403
    assert store.messages.get("CSV_001", []) == []
    assert store.facts.get("CSV_001", []) == []


@pytest.mark.parametrize(
    ("setting_name", "expected_detail"),
    [
        ("whatsapp_app_secret", "WHATSAPP_APP_SECRET is not configured"),
        ("whatsapp_phone_number_id", "WHATSAPP_PHONE_NUMBER_ID is not configured"),
    ],
)
def test_post_reports_missing_security_configuration(
    monkeypatch,
    setting_name: str,
    expected_detail: str,
) -> None:
    monkeypatch.setattr(settings, setting_name, None)
    response = _post_signed(_inbound_payload(message_id="wamid.MISSING_CONFIG"))

    assert response.status_code == 503
    assert response.json()["detail"] == expected_detail


def test_parser_normalizes_batched_messages_statuses_and_unsupported_items() -> None:
    payload = {
        "object": "whatsapp_business_account",
        "entry": [
            {
                "changes": [
                    {
                        "field": "messages",
                        "value": {
                            "metadata": {"phone_number_id": PHONE_NUMBER_ID},
                            "messages": [
                                {
                                    "from": "6510000001",
                                    "id": "wamid.TEXT",
                                    "timestamp": "1780000000",
                                    "type": "text",
                                    "context": {"id": "wamid.OUTBOUND"},
                                    "text": {"body": "Cooking is allowed."},
                                },
                                {
                                    "from": "6510000001",
                                    "id": "wamid.IMAGE",
                                    "timestamp": "1780000001",
                                    "type": "image",
                                    "image": {"id": "media-id"},
                                },
                            ],
                        },
                    },
                    {
                        "field": "messages",
                        "value": {
                            "metadata": {"phone_number_id": PHONE_NUMBER_ID},
                            "statuses": [
                                {
                                    "id": "wamid.OUTBOUND",
                                    "status": "delivered",
                                    "timestamp": "1780000002",
                                    "recipient_id": "6510000001",
                                }
                            ],
                        },
                    },
                ]
            }
        ],
    }

    parsed = parse_whatsapp_payload(payload)

    assert len(parsed.messages) == 1
    assert parsed.messages[0].message_id == "wamid.TEXT"
    assert parsed.messages[0].reply_to_message_id == "wamid.OUTBOUND"
    assert parsed.messages[0].received_at == "2026-05-28T20:26:40+00:00"
    assert len(parsed.delivery_updates) == 1
    assert parsed.delivery_updates[0].status == "delivered"
    assert parsed.ignored_count == 1


def test_signed_reply_routes_by_context_and_extracts_only_once(monkeypatch) -> None:
    assert client.post("/api/imports/seed").status_code == 200
    outreach = client.post(
        "/api/outreach/start",
        json={
            "session_id": "SESSION_WEBHOOK",
            "listing_ids": ["CSV_001"],
            "channel": "WHATSAPP",
        },
    ).json()
    outbound_id = outreach["sent"][0]["delivery"]["message_id"]
    payload = _inbound_payload(
        message_id="wamid.INBOUND_CONTEXT",
        from_phone="6599999999",
        context_id=outbound_id,
        text="Cooking is allowed and visitors are allowed.",
    )

    extract_calls = 0
    real_extract = orchestrator.extract_facts

    def counting_extract(*args, **kwargs):
        nonlocal extract_calls
        extract_calls += 1
        return real_extract(*args, **kwargs)

    monkeypatch.setattr(orchestrator, "extract_facts", counting_extract)
    first = _post_signed(payload)
    second = _post_signed(payload)

    assert first.status_code == 200
    assert first.json()["processed_messages"] == 1
    assert second.status_code == 200
    assert second.json()["duplicate_messages"] == 1
    assert extract_calls == 1
    conversation = store.messages["CSV_001"]
    inbound = [message for message in conversation if message.direction.value == "inbound"]
    assert len(inbound) == 1
    assert inbound[0].message_id == "wamid.INBOUND_CONTEXT"
    assert inbound[0].reply_to_message_id == outbound_id
    assert inbound[0].channel == "WHATSAPP_CLOUD"
    facts = store.facts["CSV_001"]
    assert facts
    assert all(fact.source_message_id == "wamid.INBOUND_CONTEXT" for fact in facts)


def test_reply_routes_by_approved_contact_phone_without_context() -> None:
    assert client.post("/api/imports/seed").status_code == 200
    response = _post_signed(
        _inbound_payload(
            message_id="wamid.INBOUND_PHONE",
            from_phone="6510000002",
            text="Laundry is allowed twice a week.",
        )
    )

    assert response.status_code == 200
    assert response.json()["processed_messages"] == 1
    assert store.messages["CSV_002"][-1].message_id == "wamid.INBOUND_PHONE"


def test_ambiguous_sender_is_not_guessed() -> None:
    assert client.post("/api/imports/seed").status_code == 200
    second_contact = store.contacts["CSV_002"]
    second_contact.phone = store.contacts["CSV_001"].phone
    store.contacts["CSV_002"] = second_contact

    response = _post_signed(
        _inbound_payload(
            message_id="wamid.AMBIGUOUS",
            from_phone="6510000001",
        )
    )

    assert response.status_code == 200
    assert response.json()["ignored_messages"] == 1
    assert store.messages.get("CSV_001", []) == []
    assert store.messages.get("CSV_002", []) == []


def test_delivery_updates_persist_and_failed_status_updates_outreach(
    monkeypatch,
) -> None:
    assert client.post("/api/imports/seed").status_code == 200
    published: list[tuple[str, dict]] = []
    monkeypatch.setattr(
        orchestrator.event_bus,
        "publish",
        lambda event_type, payload: published.append((event_type, payload)),
    )
    outreach_response = client.post(
        "/api/outreach/start",
        json={
            "session_id": "SESSION_STATUS",
            "listing_ids": ["CSV_001"],
            "channel": "WHATSAPP",
        },
    ).json()
    outbound_id = outreach_response["sent"][0]["delivery"]["message_id"]
    published.clear()

    delivered = _post_signed(_status_payload(outbound_id, "delivered"))
    duplicate_delivered = _post_signed(_status_payload(outbound_id, "delivered"))
    failed = _post_signed(_status_payload(outbound_id, "failed", error_code=131026))

    assert delivered.status_code == 200
    assert delivered.json()["delivery_updates"] == 1
    assert duplicate_delivered.status_code == 200
    assert duplicate_delivered.json()["delivery_updates"] == 0
    assert duplicate_delivered.json()["duplicate_delivery_updates"] == 1
    assert failed.status_code == 200
    assert failed.json()["delivery_updates"] == 1
    outbound = store.messages["CSV_001"][0]
    assert outbound.delivery_status == "FAILED"
    assert outbound.delivery_updated_at == "2026-05-28T20:26:42+00:00"
    assert store.outreach["CSV_001"].status.value == "FAILED"
    assert [event for event, _ in published] == [
        "MESSAGE_DELIVERY_UPDATED",
        "MESSAGE_DELIVERY_UPDATED",
    ]


def test_webhook_receipt_deduplication_survives_store_reinstantiation(
    isolated_database,
) -> None:
    assert store.claim_webhook_message("wamid.PERSISTED") is True
    store.complete_webhook_message("wamid.PERSISTED", "PROCESSED")

    restarted = SQLiteStore(isolated_database)

    assert restarted.claim_webhook_message("wamid.PERSISTED") is False


def test_delivery_receipt_deduplication_survives_store_reinstantiation(
    isolated_database,
) -> None:
    assert store.claim_webhook_delivery(
        "wamid.DELIVERY_PERSISTED", "DELIVERED", "2026-08-21T12:00:00+00:00"
    ) is True
    store.complete_webhook_delivery(
        "wamid.DELIVERY_PERSISTED",
        "DELIVERED",
        "2026-08-21T12:00:00+00:00",
        "PROCESSED",
    )

    restarted = SQLiteStore(isolated_database)

    assert restarted.claim_webhook_delivery(
        "wamid.DELIVERY_PERSISTED", "DELIVERED", "2026-08-21T12:00:00+00:00"
    ) is False


def test_signed_malformed_payload_returns_400_without_echoing_payload() -> None:
    payload = {"object": "not_whatsapp", "secret_field": "must-not-echo"}
    response = _post_signed(payload)

    assert response.status_code == 400
    assert response.json() == {"detail": "Invalid WhatsApp webhook payload"}
    assert "must-not-echo" not in response.text


def _inbound_payload(
    *,
    message_id: str,
    from_phone: str = "6510000001",
    context_id: str | None = None,
    text: str = "Cooking is allowed.",
) -> dict:
    message = {
        "from": from_phone,
        "id": message_id,
        "timestamp": "1780000000",
        "type": "text",
        "text": {"body": text},
    }
    if context_id:
        message["context"] = {"id": context_id}
    return _payload_value({"messages": [message]})


def _status_payload(message_id: str, status: str, error_code: int | None = None) -> dict:
    delivery = {
        "id": message_id,
        "status": status,
        "timestamp": "1780000002",
        "recipient_id": "6510000001",
    }
    if error_code is not None:
        delivery["errors"] = [{"code": error_code, "title": "Provider error"}]
    return _payload_value({"statuses": [delivery]})


def _payload_value(content: dict) -> dict:
    return {
        "object": "whatsapp_business_account",
        "entry": [
            {
                "id": "waba-id",
                "changes": [
                    {
                        "field": "messages",
                        "value": {
                            "messaging_product": "whatsapp",
                            "metadata": {
                                "display_phone_number": "6590000000",
                                "phone_number_id": PHONE_NUMBER_ID,
                            },
                            **content,
                        },
                    }
                ],
            }
        ],
    }


def _raw(payload: dict) -> bytes:
    return json.dumps(payload, separators=(",", ":")).encode("utf-8")


def _signature(raw_body: bytes) -> str:
    digest = hmac.new(APP_SECRET.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()
    return f"sha256={digest}"


def _post_signed(payload: dict):
    raw_body = _raw(payload)
    return client.post(
        "/webhooks/whatsapp",
        content=raw_body,
        headers={
            "Content-Type": "application/json",
            "X-Hub-Signature-256": _signature(raw_body),
        },
    )
