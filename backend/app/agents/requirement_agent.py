import re

from pydantic import ValidationError

from backend.app.adapters.llm.base import LLMProvider, LLMProviderError
from backend.app.domain.policy import UserPolicy
from backend.app.domain.search_policy import UserSearchPolicy, finalize_search_policy


AREA_ALIASES = {
    "clementi": ["Clementi", "West Coast", "Clementi New Town"],
    "클레멘티": ["Clementi", "West Coast", "Clementi New Town"],
    "west coast": ["West Coast", "Clementi"],
    "jurong east": ["Jurong East"],
    "주롱 이스트": ["Jurong East"],
}
MRT_ALIASES = {
    "clementi": "Clementi MRT", "클레멘티": "Clementi MRT",
    "jurong east": "Jurong East MRT", "주롱 이스트": "Jurong East MRT",
}
AMOUNT = r"(?:s\$|\$)?\s*([0-9][0-9,]*)\s*(?:sgd|달러)?"


def parse_requirement(message: str) -> UserSearchPolicy:
    """Deterministically extract rental search requirements from one chat turn."""
    text = message.casefold()
    policy = UserSearchPolicy()
    for key, names in AREA_ALIASES.items():
        if key in text:
            policy.area.names = names
            break
    for key, mrt_name in MRT_ALIASES.items():
        if re.search(rf"{re.escape(key)}\s*(?:mrt\s*(?:근처)?|역\s*근처)", text):
            policy.area.mrt_names = [mrt_name]
            break

    policy.rent.min_monthly, policy.rent.max_monthly = _extract_budget(text)

    if _contains_any(text, ["no cooking", "cooking not allowed", "요리 불가"]):
        policy.hard_constraints.cooking_allowed = False
    elif _contains_any(text, ["cooking", "cook", "요리 가능", "요리 가능한"]):
        policy.hard_constraints.cooking_allowed = True
    if _contains_any(text, ["no visitors", "visitors not allowed", "방문객 불가"]):
        policy.preferences.visitors_allowed = False
    elif _contains_any(text, ["visitor", "visitors", "방문객 가능", "방문객 가능한"]):
        policy.preferences.visitors_allowed = True

    policy.room_type = _extract_room_type(text)
    policy.move_in_date = _extract_move_in_date(text)
    policy.lease_duration_months = _extract_lease_duration(text)
    return finalize_search_policy(policy)


def _extract_budget(text: str) -> tuple[int | None, int | None]:
    for pattern in [
        rf"{AMOUNT}\s*(?:to|[-~–])\s*{AMOUNT}",
        rf"between\s*{AMOUNT}\s*and\s*{AMOUNT}",
        rf"{AMOUNT}\s*부터\s*{AMOUNT}\s*까지",
    ]:
        match = re.search(pattern, text)
        if match:
            return _amount(match.group(1)), _amount(match.group(2))
    minimum = _marked_amount(
        text, ["above", "over", "at least", "from", "minimum", "min"], ["이상"]
    )
    maximum = _marked_amount(
        text, ["under", "below", "up to", "maximum", "max"], ["이하", "까지"]
    )
    return minimum, maximum


def _marked_amount(text: str, before: list[str], after: list[str]) -> int | None:
    for marker in sorted(before, key=len, reverse=True):
        match = re.search(rf"\b{re.escape(marker)}\b\s*{AMOUNT}", text)
        if match:
            return _amount(match.group(1))
    for marker in after:
        match = re.search(rf"{AMOUNT}\s*{re.escape(marker)}", text)
        if match:
            return _amount(match.group(1))
    return None


def _amount(value: str) -> int:
    return int(value.replace(",", ""))


def _contains_any(text: str, phrases: list[str]) -> bool:
    return any(phrase in text for phrase in phrases)


def _extract_room_type(text: str) -> str | None:
    if _contains_any(text, ["common room", "공용방", "일반방"]):
        return "COMMON_ROOM"
    if _contains_any(text, ["master room", "마스터룸"]):
        return "MASTER_ROOM"
    if _contains_any(text, ["studio", "스튜디오"]):
        return "STUDIO"
    return None


def _extract_move_in_date(text: str) -> str | None:
    months = {
        "january": "January", "february": "February", "march": "March",
        "april": "April", "may": "May", "june": "June", "july": "July",
        "august": "August", "september": "September", "october": "October",
        "november": "November", "december": "December",
    }
    if not re.search(r"move\s+in|moving\s+in|입주", text):
        return None
    fragment = text
    for name, canonical in months.items():
        if name in fragment:
            day = re.search(rf"([0-9]{{1,2}})\s*{name}|{name}\s*([0-9]{{1,2}})", fragment)
            value = next((group for group in day.groups() if group), None) if day else None
            return f"{value} {canonical}" if value else canonical
    korean = re.search(r"([0-9]{1,2})월(?:\s*([0-9]{1,2})일)?", fragment)
    if korean:
        month_number = _amount(korean.group(1))
        if 1 <= month_number <= 12:
            month = list(months.values())[month_number - 1]
            return f"{korean.group(2)} {month}" if korean.group(2) else month
    return None


def _extract_lease_duration(text: str) -> int | None:
    match = re.search(r"([0-9]+)\s*(?:month(?:s)?(?:\s+lease)?|개월(?:\s*계약)?)", text)
    if match:
        return _amount(match.group(1))
    if re.search(r"\b(?:one|1)\s+year(?:\s+lease)?\b|1년\s*계약", text):
        return 12
    return None


def parse_max_budget_followup(message: str) -> int | None:
    """Parse a short amount-only answer to a maximum-budget question."""
    match = re.fullmatch(
        r"\s*(?:s\$|\$)?\s*([0-9][0-9,]*)\s*(?:sgd|달러)?\s*[.!]?\s*",
        message.casefold(),
    )
    return _amount(match.group(1)) if match else None


class RequirementParsingError(RuntimeError):
    """Raised when Gemini requirements cannot be safely parsed."""


class RequirementAgent:
    """Validated legacy LLM parser retained for the existing requirements API."""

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
