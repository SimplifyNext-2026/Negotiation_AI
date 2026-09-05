from functools import lru_cache

from backend.app.adapters.llm.anthropic import AnthropicLLMProvider
from backend.app.adapters.llm.base import LLMProviderError
from backend.app.adapters.property.mock import MockPropertyAdapter
from backend.app.agents.requirement_agent import RequirementAgent
from backend.app.negotiation.agent import NegotiationAgent
from backend.app.config import Settings
from backend.app.property.search_service import PropertySearchService


@lru_cache
def get_settings() -> Settings:
    return Settings.from_env()


def get_requirement_agent() -> RequirementAgent:
    current = get_settings()
    if not current.anthropic_api_key:
        raise LLMProviderError(
            "ANTHROPIC_API_KEY is not configured; add it to .env before parsing"
        )
    return RequirementAgent(
        AnthropicLLMProvider(
            api_key=current.anthropic_api_key,
            model=current.anthropic_model,
            max_tokens=current.anthropic_max_tokens,
        )
    )


@lru_cache
def get_chat_requirement_agent() -> RequirementAgent | None:
    """Return the natural-language parser when configured; chat has a safe fallback."""
    current = get_settings()
    if not current.anthropic_api_key:
        return None
    return RequirementAgent(
        AnthropicLLMProvider(
            api_key=current.anthropic_api_key,
            model=current.anthropic_model,
            max_tokens=current.anthropic_max_tokens,
        )
    )


@lru_cache
def get_negotiation_agent() -> NegotiationAgent | None:
    """Return the model-backed strategy when configured; the counter has a floor."""
    current = get_settings()
    if not current.anthropic_api_key:
        return None
    return NegotiationAgent(
        AnthropicLLMProvider(
            api_key=current.anthropic_api_key,
            model=current.anthropic_strategy_model,
            max_tokens=current.anthropic_max_tokens,
        )
    )


@lru_cache
def get_search_service() -> PropertySearchService:
    current = get_settings()
    return PropertySearchService(MockPropertyAdapter(current.mock_listings_path))
