from fastapi import APIRouter


router = APIRouter(prefix="/webhooks/whatsapp", tags=["whatsapp"])


@router.get("")
def verify_webhook():
    return {"status": "webhook verification stub"}


@router.post("")
def receive_webhook(payload: dict):
    return {"status": "received", "payload": payload}
