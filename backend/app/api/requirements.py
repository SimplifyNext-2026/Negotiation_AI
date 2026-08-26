from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from backend.app.adapters.llm.base import LLMProviderError
from backend.app.agents.requirement_agent import RequirementParsingError
from backend.app.api.dependencies import get_requirement_agent
from backend.app.domain.policy import UserPolicy


router = APIRouter(prefix="/api/requirements", tags=["requirements"])


class ParseRequirementsRequest(BaseModel):
    message: str = Field(min_length=1)


class ParseRequirementsResponse(BaseModel):
    policy: UserPolicy


@router.post("/parse", response_model=ParseRequirementsResponse)
async def parse_requirements(
    request: ParseRequirementsRequest,
) -> ParseRequirementsResponse:
    try:
        policy = get_requirement_agent().parse(request.message)
    except LLMProviderError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except RequirementParsingError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    return ParseRequirementsResponse(policy=policy)
