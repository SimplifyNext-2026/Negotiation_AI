from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field, field_validator

from backend.app.domain.listing import ListingCard
from backend.app.domain.search_policy import UserSearchPolicy
from backend.app.agents.requirement_agent import RequirementAgent
from backend.app.api.dependencies import get_chat_requirement_agent
from backend.app.orchestrator import handle_chat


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
    return ChatResponse.model_validate(
        handle_chat(
            request.session_id,
            request.message,
            requirement_agent=requirement_agent,
        )
    )
