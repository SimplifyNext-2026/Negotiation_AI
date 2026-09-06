from abc import ABC, abstractmethod

from backend.app.domain.negotiation import NegotiationMove
from backend.app.domain.policy import UserPolicy
from backend.app.domain.search_policy import UserSearchPolicy


class LlmAdapter:
    def extract_json(self, prompt: str) -> dict:
        raise NotImplementedError


class LLMProviderError(RuntimeError):
    """Raised when a language-model provider cannot produce a valid policy."""


class LLMProvider(ABC):
    @abstractmethod
    def parse_user_policy(self, text: str) -> UserPolicy:
        """Convert natural language into a validated mock-search policy."""

    def parse_search_policy(self, text: str) -> UserSearchPolicy:
        """Convert one live-chat turn into a validated approved-listing policy."""
        raise LLMProviderError("Live search-policy parsing is not supported")

    def propose_negotiation(self, briefing: str) -> NegotiationMove:
        """Choose the next counterproposal from one negotiation briefing."""
        raise LLMProviderError("Negotiation strategy is not supported")
