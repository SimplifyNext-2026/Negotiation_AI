import hashlib
import hmac
import json

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import PlainTextResponse

from backend.app.config import settings
from backend.app.orchestrator import process_whatsapp_webhook
from backend.app.whatsapp.parser import WebhookPayloadError, parse_whatsapp_payload


router = APIRouter(prefix="/webhooks/whatsapp", tags=["whatsapp"])
MAX_WEBHOOK_BYTES = 1_000_000


@router.get("", response_class=PlainTextResponse)
def verify_webhook(
    mode: str | None = Query(default=None, alias="hub.mode"),
    token: str | None = Query(default=None, alias="hub.verify_token"),
    challenge: str | None = Query(default=None, alias="hub.challenge"),
) -> PlainTextResponse:
    verify_token = settings.whatsapp_verify_token
    if not verify_token:
        raise HTTPException(
            status_code=503,
            detail="WHATSAPP_VERIFY_TOKEN is not configured",
        )
    token_matches = bool(token) and hmac.compare_digest(
        token.encode("utf-8"),
        verify_token.encode("utf-8"),
    )
    if mode != "subscribe" or not token_matches or challenge is None:
        raise HTTPException(status_code=403, detail="Webhook verification failed")
    return PlainTextResponse(challenge)


@router.post("")
async def receive_webhook(request: Request) -> dict:
    app_secret = settings.whatsapp_app_secret
    if not app_secret:
        raise HTTPException(
            status_code=503,
            detail="WHATSAPP_APP_SECRET is not configured",
        )
    phone_number_id = settings.whatsapp_phone_number_id
    if not phone_number_id:
        raise HTTPException(
            status_code=503,
            detail="WHATSAPP_PHONE_NUMBER_ID is not configured",
        )

    raw_body = await request.body()
    if len(raw_body) > MAX_WEBHOOK_BYTES:
        raise HTTPException(status_code=413, detail="Webhook payload is too large")
    signature = request.headers.get("X-Hub-Signature-256")
    if not verify_webhook_signature(raw_body, signature, app_secret):
        raise HTTPException(status_code=403, detail="Invalid webhook signature")

    try:
        payload = json.loads(raw_body)
        parsed = parse_whatsapp_payload(payload)
    except (json.JSONDecodeError, WebhookPayloadError) as exc:
        raise HTTPException(
            status_code=400,
            detail="Invalid WhatsApp webhook payload",
        ) from exc

    result = process_whatsapp_webhook(
        parsed,
        expected_phone_number_id=phone_number_id,
    )
    return {"status": "processed", **result}


def verify_webhook_signature(
    raw_body: bytes,
    signature: str | None,
    app_secret: str,
) -> bool:
    if not signature or not signature.startswith("sha256="):
        return False
    expected = "sha256=" + hmac.new(
        app_secret.encode("utf-8"),
        raw_body,
        hashlib.sha256,
    ).hexdigest()
    return hmac.compare_digest(expected, signature)
