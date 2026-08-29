import re
from typing import Any

import httpx

from backend.app.adapters.messaging.base import (
    DeliveryResult,
    MessagingAdapter,
    MessagingConfigurationError,
    MessagingSendError,
)


class WhatsAppCloudAdapter(MessagingAdapter):
    channel = "WHATSAPP_CLOUD"

    def __init__(
        self,
        *,
        access_token: str | None,
        phone_number_id: str | None,
        graph_api_version: str | None,
        client: Any | None = None,
        timeout_seconds: float = 10.0,
    ) -> None:
        missing = [
            name
            for name, value in (
                ("WHATSAPP_ACCESS_TOKEN", access_token),
                ("WHATSAPP_PHONE_NUMBER_ID", phone_number_id),
                ("WHATSAPP_GRAPH_API_VERSION", graph_api_version),
            )
            if not value or not value.strip()
        ]
        if missing:
            raise MessagingConfigurationError(
                "WhatsApp Cloud messaging requires: " + ", ".join(missing)
            )

        access_token = (access_token or "").strip()
        phone_number_id = (phone_number_id or "").strip()
        graph_api_version = (graph_api_version or "").strip()
        if not phone_number_id.isdigit():
            raise MessagingConfigurationError(
                "WHATSAPP_PHONE_NUMBER_ID must contain digits only"
            )
        if not re.fullmatch(r"v\d+\.\d+", graph_api_version):
            raise MessagingConfigurationError(
                "WHATSAPP_GRAPH_API_VERSION must use the form vNN.N"
            )
        if timeout_seconds <= 0:
            raise MessagingConfigurationError(
                "WhatsApp request timeout must be greater than zero"
            )

        self._access_token = access_token
        self._endpoint = (
            f"https://graph.facebook.com/{graph_api_version}/"
            f"{phone_number_id}/messages"
        )
        self._client = client
        self._timeout_seconds = timeout_seconds

    def send_message(self, contact_phone: str, message: str) -> DeliveryResult:
        recipient = _normalize_phone_number(contact_phone)
        if not message or not message.strip():
            raise MessagingSendError(
                "WhatsApp message body must not be empty",
                code="invalid_message",
            )

        try:
            response = self._post_message(recipient, message)
        except httpx.TimeoutException as exc:
            raise MessagingSendError(
                "WhatsApp Cloud API request timed out",
                code="provider_timeout",
            ) from exc
        except httpx.RequestError as exc:
            raise MessagingSendError(
                "WhatsApp Cloud API could not be reached",
                code="provider_unavailable",
            ) from exc

        if not 200 <= response.status_code < 300:
            provider_code = _provider_error_code(response)
            raise MessagingSendError(
                f"WhatsApp Cloud API rejected the message (HTTP {response.status_code})",
                code=provider_code,
            )

        try:
            payload = response.json()
            message_id = payload["messages"][0]["id"]
        except (ValueError, KeyError, IndexError, TypeError) as exc:
            raise MessagingSendError(
                "WhatsApp Cloud API returned an invalid send response",
                code="invalid_provider_response",
            ) from exc
        if not isinstance(message_id, str) or not message_id:
            raise MessagingSendError(
                "WhatsApp Cloud API returned an invalid message ID",
                code="invalid_provider_response",
            )

        return DeliveryResult(
            message_id=message_id,
            status="ACCEPTED",
            channel=self.channel,
            body=message,
        )

    def _post_message(self, recipient: str, message: str) -> httpx.Response:
        request = {
            "url": self._endpoint,
            "headers": {
                "Authorization": f"Bearer {self._access_token}",
                "Content-Type": "application/json",
            },
            "json": {
                "messaging_product": "whatsapp",
                "recipient_type": "individual",
                "to": recipient,
                "type": "text",
                "text": {"preview_url": False, "body": message},
            },
            "timeout": self._timeout_seconds,
        }
        if self._client is not None:
            return self._client.post(**request)
        with httpx.Client() as client:
            return client.post(**request)


def _normalize_phone_number(value: str) -> str:
    if not value or not re.fullmatch(r"\+?[0-9\s().-]+", value.strip()):
        raise MessagingSendError(
            "Contact phone must be a valid international number",
            code="invalid_recipient",
        )
    normalized = re.sub(r"\D", "", value)
    if not 8 <= len(normalized) <= 15:
        raise MessagingSendError(
            "Contact phone must contain 8 to 15 digits",
            code="invalid_recipient",
        )
    return normalized


def _provider_error_code(response: Any) -> str:
    try:
        code = response.json().get("error", {}).get("code")
    except (ValueError, AttributeError, TypeError):
        code = None
    return f"provider_{code}" if code is not None else "provider_rejected"
