from functools import lru_cache

from backend.app.adapters.llm.base import LLMProviderError
from backend.app.adapters.llm.gemini import GeminiLLMProvider
from backend.app.adapters.property.mock import MockPropertyAdapter
from backend.app.agents.requirement_agent import RequirementAgent
from backend.app.config import Settings
from backend.app.property.search_service import PropertySearchService


@lru_cache
def get_settings() -> Settings:
    return Settings.from_env()


def get_requirement_agent() -> RequirementAgent:
    current = get_settings()
    if not current.gemini_api_key:
        raise LLMProviderError(
            "GEMINI_API_KEY is not configured; add it to the environment before parsing"
        )
    return RequirementAgent(
        GeminiLLMProvider(
            api_key=current.gemini_api_key,
            model=current.gemini_model,
        )
    )


@lru_cache
def get_chat_requirement_agent() -> RequirementAgent | None:
    """Return the natural-language parser when configured; chat has a safe fallback."""
    current = get_settings()
    if not current.gemini_api_key:
        return None
    return RequirementAgent(
        GeminiLLMProvider(
            api_key=current.gemini_api_key,
            model=current.gemini_model,
        )
    )


@lru_cache
def get_search_service() -> PropertySearchService:
    current = get_settings()
    return PropertySearchService(MockPropertyAdapter(current.mock_listings_path))
