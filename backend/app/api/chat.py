from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, field_validator

from backend.app.domain.listing import ListingCard
from backend.app.domain.search_policy import UserSearchPolicy
from backend.app.agents.requirement_agent import RequirementAgent
from backend.app.api.dependencies import get_chat_requirement_agent
from backend.app.orchestrator import handle_chat
from backend.app.persistence.database import store


router = APIRouter(prefix="/api", tags=["chat"])


class ChatRequest(BaseModel):
    session_id: str = Field(min_length=1)
    message: str = Field(min_length=1)

    @field_validator("session_id", "message")
    @classmethod
    def reject_blank_values(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("must not be blank")
        return stripped


class ChatResponse(BaseModel):
    session_id: str
    policy: UserSearchPolicy
    reply: str
    listings: list[ListingCard]
    activity: list[str]


@router.post("/chat", response_model=ChatResponse)
def chat(
    request: ChatRequest,
    requirement_agent: RequirementAgent | None = Depends(get_chat_requirement_agent),
) -> ChatResponse:
    if "negotiat" in request.message.casefold():
        from backend.app.api.negotiations import start_from_chat
        try:
            return ChatResponse.model_validate(start_from_chat(request.session_id, request.message, requirement_agent=requirement_agent))
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
    return ChatResponse.model_validate(
        handle_chat(
            request.session_id,
            request.message,
            requirement_agent=requirement_agent,
        )
    )


class SessionPolicyResponse(BaseModel):
    session_id: str
    policy: UserSearchPolicy


@router.get("/chat/sessions/{session_id}", response_model=SessionPolicyResponse)
def get_session_policy(session_id: str) -> SessionPolicyResponse:
    """Return a session's stored requirements so a reload can restore its search.

    The frontend cannot infer this from the listing endpoint: an empty result
    means "no listing matched", which is not the same as "this session never
    searched", and only the latter should fall back to the unfiltered view.
    """
    policy = store.search_policies.get(session_id)
    if policy is None:
        raise HTTPException(status_code=404, detail="Session has no stored requirements")
    return SessionPolicyResponse(session_id=session_id, policy=policy)
