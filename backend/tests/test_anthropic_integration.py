from types import SimpleNamespace
from typing import Any

import pytest

from backend.app.adapters.llm.anthropic import AnthropicLLMProvider
from backend.app.adapters.llm.base import LLMProviderError
from backend.app.api.dependencies import get_settings
from backend.app.config import Settings
from backend.app.domain.policy import HardConstraints, UserPolicy
from backend.app.domain.search_policy import UserSearchPolicy


class FakeMessages:
    def __init__(self, response: Any = None, error: Exception | None = None):
        self.response = response
        self.error = error
        self.call: dict[str, Any] | None = None

    def parse(self, **kwargs: Any) -> Any:
        self.call = kwargs
        if self.error:
            raise self.error
        return self.response


class FakeAnthropicClient:
    def __init__(self, messages: FakeMessages):
        self.messages = messages


def test_anthropic_uses_structured_output_for_user_policy() -> None:
    expected = UserPolicy(
        hard_constraints=HardConstraints(max_rent=3500, min_bedrooms=2)
    )
    messages = FakeMessages(SimpleNamespace(parsed_output=expected, content=[]))
    provider = AnthropicLLMProvider(
        api_key="test-key",
        model="claude-test-model",
        client=FakeAnthropicClient(messages),
    )

    assert provider.parse_user_policy("2BR under $3500") == expected
    assert messages.call is not None
    assert messages.call["model"] == "claude-test-model"
    assert messages.call["output_format"] is UserPolicy
    assert messages.call["max_tokens"] == 4096


def test_anthropic_uses_live_search_policy_schema_for_chat() -> None:
    expected = UserSearchPolicy.model_validate(
        {
            "area": {"names": ["Clementi"], "max_mrt_minutes": 10},
            "rent": {"max_monthly": 1400},
            "room_type": "STUDIO",
            "hard_constraints": {"cooking_allowed": True},
        }
    )
    messages = FakeMessages(SimpleNamespace(parsed_output=expected, content=[]))
    provider = AnthropicLLMProvider(
        api_key="test-key",
        client=FakeAnthropicClient(messages),
    )

    assert provider.parse_search_policy("my natural language request") == expected
    assert messages.call is not None
    assert messages.call["output_format"] is UserSearchPolicy


def test_anthropic_validates_text_fallback_and_wraps_failures() -> None:
    expected = UserPolicy(hard_constraints=HardConstraints(max_rent=4000))
    response = SimpleNamespace(
        parsed_output=None,
        content=[SimpleNamespace(text=expected.model_dump_json())],
    )
    provider = AnthropicLLMProvider(
        api_key="test-key",
        client=FakeAnthropicClient(FakeMessages(response)),
    )
    assert provider.parse_user_policy("Maximum $4000") == expected

    failing = AnthropicLLMProvider(
        api_key="test-key",
        client=FakeAnthropicClient(
            FakeMessages(error=RuntimeError("quota exceeded"))
        ),
    )
    with pytest.raises(LLMProviderError, match="quota exceeded"):
        failing.parse_user_policy("Find a home")


def test_anthropic_requires_api_key_without_injected_client() -> None:
    with pytest.raises(LLMProviderError, match="ANTHROPIC_API_KEY"):
        AnthropicLLMProvider(api_key="")


def test_anthropic_settings_can_be_configured(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("ANTHROPIC_MODEL", raising=False)
    monkeypatch.delenv("ANTHROPIC_MAX_TOKENS", raising=False)
    settings = Settings.from_env()
    assert settings.anthropic_model == "claude-haiku-4-5-20251001"
    assert settings.anthropic_max_tokens == 4096

    monkeypatch.setenv("ANTHROPIC_MODEL", "claude-custom")
    monkeypatch.setenv("ANTHROPIC_MAX_TOKENS", "2048")
    settings = Settings.from_env()
    assert settings.anthropic_model == "claude-custom"
    assert settings.anthropic_max_tokens == 2048
    get_settings.cache_clear()
