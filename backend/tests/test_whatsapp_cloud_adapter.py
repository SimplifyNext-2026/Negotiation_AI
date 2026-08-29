import json

import httpx
import pytest

from backend.app.adapters.messaging.base import (
    MessagingConfigurationError,
    MessagingSendError,
)
from backend.app.adapters.messaging.factory import build_messaging_adapter
from backend.app.adapters.messaging.simulator import SimulatorAdapter
from backend.app.adapters.messaging.whatsapp_cloud import WhatsAppCloudAdapter
from backend.app.config import Settings


def test_simulator_is_the_default_messaging_adapter() -> None:
    assert isinstance(build_messaging_adapter(Settings()), SimulatorAdapter)


def test_whatsapp_cloud_mode_requires_all_configuration() -> None:
    with pytest.raises(
        MessagingConfigurationError,
        match="WHATSAPP_ACCESS_TOKEN, WHATSAPP_PHONE_NUMBER_ID, "
        "WHATSAPP_GRAPH_API_VERSION",
    ):
        build_messaging_adapter(Settings(messaging_mode="whatsapp_cloud"))


def test_unknown_messaging_mode_fails_clearly() -> None:
    with pytest.raises(MessagingConfigurationError, match="MESSAGING_MODE"):
        build_messaging_adapter(Settings(messaging_mode="carrier_pigeon"))


def test_whatsapp_cloud_sends_expected_text_payload_and_returns_message_id() -> None:
    captured: dict = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["request"] = request
        captured["payload"] = json.loads(request.content)
        return httpx.Response(
            200,
            json={
                "messaging_product": "whatsapp",
                "contacts": [{"wa_id": "6591234567"}],
                "messages": [{"id": "wamid.TEST_001"}],
            },
        )

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        adapter = WhatsAppCloudAdapter(
            access_token="secret-token",
            phone_number_id="123456789",
            graph_api_version="v99.0",
            client=client,
        )
        result = adapter.send_message("+65 9123-4567", "Hello from the rental team")

    request = captured["request"]
    assert request.url == httpx.URL(
        "https://graph.facebook.com/v99.0/123456789/messages"
    )
    assert request.headers["authorization"] == "Bearer secret-token"
    assert captured["payload"] == {
        "messaging_product": "whatsapp",
        "recipient_type": "individual",
        "to": "6591234567",
        "type": "text",
        "text": {"preview_url": False, "body": "Hello from the rental team"},
    }
    assert result.message_id == "wamid.TEST_001"
    assert result.status == "ACCEPTED"
    assert result.channel == "WHATSAPP_CLOUD"


def test_whatsapp_cloud_rejects_invalid_recipient_without_http_call() -> None:
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(200, json={"messages": [{"id": "unexpected"}]})

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        adapter = WhatsAppCloudAdapter(
            access_token="secret-token",
            phone_number_id="123456789",
            graph_api_version="v99.0",
            client=client,
        )
        with pytest.raises(MessagingSendError) as exc_info:
            adapter.send_message("not-a-phone", "Hello")

    assert exc_info.value.code == "invalid_recipient"
    assert calls == 0


def test_whatsapp_cloud_wraps_provider_error_without_exposing_secrets() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            401,
            json={
                "error": {
                    "message": "Invalid OAuth access token: secret-token",
                    "code": 190,
                }
            },
        )

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        adapter = WhatsAppCloudAdapter(
            access_token="secret-token",
            phone_number_id="123456789",
            graph_api_version="v99.0",
            client=client,
        )
        with pytest.raises(MessagingSendError) as exc_info:
            adapter.send_message("+6591234567", "Hello")

    assert exc_info.value.code == "provider_190"
    assert "HTTP 401" in str(exc_info.value)
    assert "secret-token" not in str(exc_info.value)


@pytest.mark.parametrize(
    ("handler", "expected_code"),
    [
        (
            lambda request: (_ for _ in ()).throw(
                httpx.ReadTimeout("timed out", request=request)
            ),
            "provider_timeout",
        ),
        (
            lambda request: httpx.Response(200, json={"messages": []}),
            "invalid_provider_response",
        ),
    ],
)
def test_whatsapp_cloud_handles_transport_and_response_failures(
    handler,
    expected_code: str,
) -> None:
    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        adapter = WhatsAppCloudAdapter(
            access_token="secret-token",
            phone_number_id="123456789",
            graph_api_version="v99.0",
            client=client,
        )
        with pytest.raises(MessagingSendError) as exc_info:
            adapter.send_message("+6591234567", "Hello")

    assert exc_info.value.code == expected_code
