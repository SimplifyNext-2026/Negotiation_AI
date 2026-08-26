import re
from pydantic import ValidationError

from backend.app.adapters.llm.base import LLMProvider, LLMProviderError
from backend.app.domain.policy import UserPolicy
from backend.app.domain.search_policy import UserSearchPolicy


AREA_ALIASES = {
    "clementi": ["Clementi", "West Coast", "Clementi New Town"],
    "west coast": ["West Coast", "Clementi"],
}


def parse_requirement(message: str) -> UserSearchPolicy:
    text = message.lower()
    policy = UserSearchPolicy()

    for key, names in AREA_ALIASES.items():
        if key in text:
            policy.area.names = names
            break

    minimum = _extract_amount_after(text, ["above", "over", "from", "minimum", "at least", "\uc774\uc0c1"])
    maximum = _extract_amount_after(text, ["under", "below", "up to", "maximum", "max", "\uae4c\uc9c0", "\uc774\ud558"])

    if minimum:
        policy.rent.min_monthly = minimum
    if maximum:
        policy.rent.max_monthly = maximum

    policy.needs_max_budget = maximum is None

    if "cooking" in text or "\uc694\ub9ac" in text:
        policy.hard_constraints.cooking_allowed = True
    if "visitor" in text or "visitors" in text or "\ubc29\ubb38\uac1d" in text:
        policy.preferences.visitors_allowed = True

    policy.unknowns_to_ask = ["move_in_date", "lease_duration", "room_type"]
    return policy


def _extract_amount_after(text: str, markers: list[str]) -> int | None:
    for marker in markers:
        pattern = rf"{re.escape(marker)}\s*(?:s\$|\$)?\s*([0-9,]+)"
        match = re.search(pattern, text)
        if match:
            return int(match.group(1).replace(",", ""))

        reverse_pattern = rf"(?:s\$|\$)?\s*([0-9,]+)\s*{re.escape(marker)}"
        reverse_match = re.search(reverse_pattern, text)
        if reverse_match:
            return int(reverse_match.group(1).replace(",", ""))
    return None


def parse_max_budget_followup(message: str) -> int | None:
    """Parse a short amount-only answer to a maximum-budget question."""
    match = re.fullmatch(
        r"\s*(?:s\$|\$)?\s*([0-9][0-9,]*)\s*(?:sgd)?\s*[.!]?\s*",
        message.lower(),
    )
    if not match:
        return None
    return int(match.group(1).replace(",", ""))


class RequirementParsingError(RuntimeError):
    """Raised when Gemini requirements cannot be safely parsed."""


class RequirementAgent:
    """Validated LLM-backed parser used by `/api/requirements/parse`."""

    def __init__(self, provider: LLMProvider):
        self._provider = provider

    def parse(self, text: str) -> UserPolicy:
        if not text or not text.strip():
            raise RequirementParsingError("Requirement message must not be empty")

        try:
            policy = self._provider.parse_user_policy(text.strip())
            return UserPolicy.model_validate(policy)
        except (LLMProviderError, ValidationError, ValueError) as exc:
            raise RequirementParsingError(f"Could not parse requirements: {exc}") from exc
