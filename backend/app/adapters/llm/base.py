from abc import ABC, abstractmethod

from backend.app.domain.policy import UserPolicy


class LlmAdapter:
    def extract_json(self, prompt: str) -> dict:
        raise NotImplementedError


class LLMProviderError(RuntimeError):
    """Raised when a language-model provider cannot produce a valid policy."""


class LLMProvider(ABC):
    @abstractmethod
    def parse_user_policy(self, text: str) -> UserPolicy:
        """Convert natural language into a validated mock-search policy."""
