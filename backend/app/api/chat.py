from fastapi import APIRouter
from pydantic import BaseModel
from backend.app.orchestrator import handle_chat


router = APIRouter(prefix="/api", tags=["chat"])


class ChatRequest(BaseModel):
    session_id: str
    message: str


@router.post("/chat")
def chat(request: ChatRequest):
    return handle_chat(request.session_id, request.message)
