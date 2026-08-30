from types import SimpleNamespace
from typing import Any

import pytest

from backend.app.adapters.llm.base import LLMProvider, LLMProviderError
from backend.app.adapters.llm.gemini import GeminiLLMProvider
from backend.app.agents.requirement_agent import (
    RequirementAgent,
    RequirementParsingError,
)
from backend.app.api.dependencies import get_settings
from backend.app.config import Settings
from backend.app.domain.policy import HardConstraints, UserPolicy
from backend.app.domain.search_policy import UserSearchPolicy


class FakeModels:
    def __init__(self, response: Any = None, error: Exception | None = None):
        self.response = response
        self.error = error
        self.call: dict[str, Any] | None = None

    def generate_content(self, **kwargs: Any) -> Any:
        self.call = kwargs
        if self.error:
            raise self.error
        return self.response


class FakeGeminiClient:
    def __init__(self, models: FakeModels):
        self.models = models


def test_gemini_uses_structured_output() -> None:
    expected = UserPolicy(
        hard_constraints=HardConstraints(max_rent=3500, min_bedrooms=2)
    )
    models = FakeModels(SimpleNamespace(parsed=expected, text=None))
    provider = GeminiLLMProvider(
        api_key="test-key",
        model="gemini-test-model",
        client=FakeGeminiClient(models),
    )

    assert provider.parse_user_policy("2BR under $3500") == expected
    assert models.call is not None
    assert models.call["model"] == "gemini-test-model"
    assert models.call["config"]["response_schema"] is UserPolicy


def test_gemini_uses_live_search_policy_schema_for_chat() -> None:
    expected = UserSearchPolicy.model_validate(
        {
            "area": {"names": ["Clementi"], "max_mrt_minutes": 10},
            "rent": {"max_monthly": 1400},
            "room_type": "STUDIO",
            "hard_constraints": {"cooking_allowed": True},
        }
    )
    models = FakeModels(SimpleNamespace(parsed=expected, text=None))
    provider = GeminiLLMProvider(
        api_key="test-key",
        model="gemini-test-model",
        client=FakeGeminiClient(models),
    )

    assert provider.parse_search_policy("my natural language request") == expected
    assert models.call is not None
    assert models.call["config"]["response_schema"] is UserSearchPolicy


def test_gemini_validates_json_fallback_and_wraps_failures() -> None:
    response = SimpleNamespace(
        parsed=None,
        text=UserPolicy(
            hard_constraints=HardConstraints(max_rent=4000)
        ).model_dump_json(),
    )
    provider = GeminiLLMProvider(
        api_key="test-key", client=FakeGeminiClient(FakeModels(response))
    )
    assert provider.parse_user_policy("Maximum $4000").hard_constraints.max_rent == 4000

    failing = GeminiLLMProvider(
        api_key="test-key",
        client=FakeGeminiClient(FakeModels(error=RuntimeError("quota exceeded"))),
    )
    with pytest.raises(LLMProviderError, match="quota exceeded"):
        failing.parse_user_policy("Find a home")


def test_gemini_requires_api_key_without_injected_client() -> None:
    with pytest.raises(LLMProviderError, match="GEMINI_API_KEY"):
        GeminiLLMProvider(api_key="")


class FakeProvider(LLMProvider):
    def parse_user_policy(self, text: str) -> UserPolicy:
        return UserPolicy(hard_constraints=HardConstraints(max_rent=3500))


class FailingProvider(LLMProvider):
    def parse_user_policy(self, text: str) -> UserPolicy:
        raise LLMProviderError("provider unavailable")


def test_requirement_agent_validates_input_and_provider_errors() -> None:
    assert RequirementAgent(FakeProvider()).parse(
        "under $3500"
    ).hard_constraints.max_rent == 3500
    with pytest.raises(RequirementParsingError, match="must not be empty"):
        RequirementAgent(FakeProvider()).parse("  ")
    with pytest.raises(RequirementParsingError, match="provider unavailable"):
        RequirementAgent(FailingProvider()).parse("Find a home")


def test_gemini_settings_can_be_configured(monkeypatch: object) -> None:
    monkeypatch.delenv("GEMINI_MODEL", raising=False)  # type: ignore[attr-defined]
    assert Settings.from_env().gemini_model == "gemini-3.5-flash-lite"
    monkeypatch.setenv("GEMINI_MODEL", "gemini-custom")  # type: ignore[attr-defined]
    assert Settings.from_env().gemini_model == "gemini-custom"
    get_settings.cache_clear()
