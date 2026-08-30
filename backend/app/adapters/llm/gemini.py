from typing import Any

from pydantic import ValidationError

from backend.app.adapters.llm.base import LLMProvider, LLMProviderError
from backend.app.adapters.llm.prompts import SEARCH_POLICY_PROMPT, SYSTEM_PROMPT
from backend.app.domain.policy import UserPolicy
from backend.app.domain.search_policy import UserSearchPolicy


class GeminiLLMProvider(LLMProvider):
    """Gemini implementation using Pydantic structured output."""

    def __init__(
        self,
        api_key: str,
        model: str = "gemini-3.5-flash-lite",
        client: Any = None,
    ):
        if not api_key and client is None:
            raise LLMProviderError("GEMINI_API_KEY is not configured")

        if client is None:
            try:
                from google import genai
            except ImportError as exc:
                raise LLMProviderError(
                    "The google-genai package is not installed; "
                    "run npm run setup:backend"
                ) from exc
            client = genai.Client(api_key=api_key)

        self._client = client
        self._model = model

    def parse_user_policy(self, text: str) -> UserPolicy:
        try:
            response = self._client.models.generate_content(
                model=self._model,
                contents=text,
                config={
                    "system_instruction": SYSTEM_PROMPT,
                    "response_mime_type": "application/json",
                    "response_schema": UserPolicy,
                },
            )

            parsed = getattr(response, "parsed", None)
            if parsed is not None:
                return UserPolicy.model_validate(parsed)

            response_text = getattr(response, "text", None)
            if response_text:
                return UserPolicy.model_validate_json(response_text)

            raise LLMProviderError("Gemini returned no parsed policy")
        except LLMProviderError:
            raise
        except (ValidationError, ValueError, TypeError) as exc:
            raise LLMProviderError(f"Gemini returned an invalid policy: {exc}") from exc
        except Exception as exc:
            raise LLMProviderError(f"Gemini policy parsing failed: {exc}") from exc

    def parse_search_policy(self, text: str) -> UserSearchPolicy:
        try:
            response = self._client.models.generate_content(
                model=self._model,
                contents=text,
                config={
                    "system_instruction": SEARCH_POLICY_PROMPT,
                    "response_mime_type": "application/json",
                    "response_schema": UserSearchPolicy,
                },
            )
            parsed = getattr(response, "parsed", None)
            if parsed is not None:
                return UserSearchPolicy.model_validate(parsed)
            response_text = getattr(response, "text", None)
            if response_text:
                return UserSearchPolicy.model_validate_json(response_text)
            raise LLMProviderError("Gemini returned no parsed search policy")
        except LLMProviderError:
            raise
        except (ValidationError, ValueError, TypeError) as exc:
            raise LLMProviderError(
                f"Gemini returned an invalid search policy: {exc}"
            ) from exc
        except Exception as exc:
            raise LLMProviderError(
                f"Gemini search-policy parsing failed: {exc}"
            ) from exc
