from typing import Any, TypeVar

from pydantic import BaseModel, ValidationError

from backend.app.adapters.llm.base import LLMProvider, LLMProviderError
from backend.app.adapters.llm.prompts import (
    NEGOTIATION_PROMPT,
    SEARCH_POLICY_PROMPT,
    SYSTEM_PROMPT,
)
from backend.app.domain.negotiation import NegotiationMove
from backend.app.domain.policy import UserPolicy
from backend.app.domain.search_policy import UserSearchPolicy


PolicyModel = TypeVar("PolicyModel", bound=BaseModel)


class AnthropicLLMProvider(LLMProvider):
    """Claude implementation using Anthropic structured outputs."""

    def __init__(
        self,
        api_key: str,
        model: str = "claude-haiku-4-5-20251001",
        client: Any = None,
        max_tokens: int = 4096,
    ) -> None:
        if not api_key and client is None:
            raise LLMProviderError("ANTHROPIC_API_KEY is not configured")
        if max_tokens <= 0:
            raise LLMProviderError("ANTHROPIC_MAX_TOKENS must be greater than zero")

        if client is None:
            try:
                import anthropic
            except ImportError as exc:
                raise LLMProviderError(
                    "The anthropic package is not installed; run npm run setup:backend"
                ) from exc
            client = anthropic.Anthropic(api_key=api_key)

        self._client = client
        self._model = model
        self._max_tokens = max_tokens

    def parse_user_policy(self, text: str) -> UserPolicy:
        return self._parse_policy(text, UserPolicy, SYSTEM_PROMPT)

    def parse_search_policy(self, text: str) -> UserSearchPolicy:
        return self._parse_policy(text, UserSearchPolicy, SEARCH_POLICY_PROMPT)

    def propose_negotiation(self, briefing: str) -> NegotiationMove:
        return self._parse_policy(briefing, NegotiationMove, NEGOTIATION_PROMPT)

    def _parse_policy(
        self,
        text: str,
        schema: type[PolicyModel],
        system_prompt: str,
    ) -> PolicyModel:
        try:
            response = self._client.messages.parse(
                model=self._model,
                max_tokens=self._max_tokens,
                system=system_prompt,
                messages=[{"role": "user", "content": text}],
                output_format=schema,
            )
            parsed = getattr(response, "parsed_output", None)
            if parsed is not None:
                return schema.model_validate(parsed)

            response_text = _response_text(response)
            if response_text:
                return schema.model_validate_json(response_text)
            raise LLMProviderError("Claude returned no parsed policy")
        except LLMProviderError:
            raise
        except (ValidationError, ValueError, TypeError) as exc:
            raise LLMProviderError(
                f"Claude returned an invalid {schema.__name__}: {exc}"
            ) from exc
        except Exception as exc:
            raise LLMProviderError(f"Claude policy parsing failed: {exc}") from exc


def _response_text(response: Any) -> str | None:
    for block in getattr(response, "content", []) or []:
        text = getattr(block, "text", None)
        if isinstance(text, str) and text.strip():
            return text
    return None
