from datetime import datetime, timezone

from pydantic import BaseModel, Field


class WebhookPayloadError(ValueError):
    """Raised when a payload is not a WhatsApp Business webhook envelope."""


class InboundWhatsAppMessage(BaseModel):
    message_id: str
    from_phone: str
    text: str
    received_at: str | None = None
    reply_to_message_id: str | None = None
    phone_number_id: str | None = None


class WhatsAppDeliveryUpdate(BaseModel):
    message_id: str
    status: str
    occurred_at: str | None = None
    recipient_phone: str | None = None
    phone_number_id: str | None = None
    error_codes: list[str] = Field(default_factory=list)


class ParsedWhatsAppPayload(BaseModel):
    messages: list[InboundWhatsAppMessage] = Field(default_factory=list)
    delivery_updates: list[WhatsAppDeliveryUpdate] = Field(default_factory=list)
    ignored_count: int = 0


def parse_whatsapp_payload(payload: dict) -> ParsedWhatsAppPayload:
    if (
        not isinstance(payload, dict)
        or payload.get("object") != "whatsapp_business_account"
    ):
        raise WebhookPayloadError("Expected a WhatsApp Business Account payload")

    parsed = ParsedWhatsAppPayload()
    entries = payload.get("entry", [])
    if not isinstance(entries, list):
        raise WebhookPayloadError("WhatsApp webhook entry must be a list")

    for entry in entries:
        if not isinstance(entry, dict):
            parsed.ignored_count += 1
            continue
        changes = entry.get("changes", [])
        if not isinstance(changes, list):
            parsed.ignored_count += 1
            continue
        for change in changes:
            if not isinstance(change, dict) or change.get("field") != "messages":
                parsed.ignored_count += 1
                continue
            value = change.get("value")
            if not isinstance(value, dict):
                parsed.ignored_count += 1
                continue
            metadata = value.get("metadata")
            phone_number_id = (
                str(metadata.get("phone_number_id"))
                if isinstance(metadata, dict) and metadata.get("phone_number_id")
                else None
            )
            parsed.ignored_count += _parse_messages(
                value.get("messages", []), phone_number_id, parsed.messages
            )
            parsed.ignored_count += _parse_delivery_updates(
                value.get("statuses", []), phone_number_id, parsed.delivery_updates
            )
    return parsed


def _parse_messages(
    messages: object,
    phone_number_id: str | None,
    output: list[InboundWhatsAppMessage],
) -> int:
    if messages is None:
        return 0
    if not isinstance(messages, list):
        return 1

    ignored = 0
    for message in messages:
        if not isinstance(message, dict) or message.get("type") != "text":
            ignored += 1
            continue
        text = message.get("text")
        body = text.get("body") if isinstance(text, dict) else None
        message_id = message.get("id")
        from_phone = message.get("from")
        if not all(
            isinstance(value, str) and value
            for value in (message_id, from_phone, body)
        ):
            ignored += 1
            continue
        context = message.get("context")
        reply_to = context.get("id") if isinstance(context, dict) else None
        output.append(
            InboundWhatsAppMessage(
                message_id=message_id,
                from_phone=from_phone,
                text=body,
                received_at=_iso_timestamp(message.get("timestamp")),
                reply_to_message_id=reply_to if isinstance(reply_to, str) else None,
                phone_number_id=phone_number_id,
            )
        )
    return ignored


def _parse_delivery_updates(
    statuses: object,
    phone_number_id: str | None,
    output: list[WhatsAppDeliveryUpdate],
) -> int:
    if statuses is None:
        return 0
    if not isinstance(statuses, list):
        return 1

    ignored = 0
    for status in statuses:
        if not isinstance(status, dict):
            ignored += 1
            continue
        message_id = status.get("id")
        status_name = status.get("status")
        if not all(
            isinstance(value, str) and value
            for value in (message_id, status_name)
        ):
            ignored += 1
            continue
        errors = status.get("errors", [])
        error_codes = (
            [
                str(error["code"])
                for error in errors
                if isinstance(error, dict) and error.get("code") is not None
            ]
            if isinstance(errors, list)
            else []
        )
        recipient = status.get("recipient_id")
        output.append(
            WhatsAppDeliveryUpdate(
                message_id=message_id,
                status=status_name,
                occurred_at=_iso_timestamp(status.get("timestamp")),
                recipient_phone=recipient if isinstance(recipient, str) else None,
                phone_number_id=phone_number_id,
                error_codes=error_codes,
            )
        )
    return ignored


def _iso_timestamp(value: object) -> str | None:
    try:
        return datetime.fromtimestamp(int(str(value)), timezone.utc).isoformat()
    except (TypeError, ValueError, OSError, OverflowError):
        return None
