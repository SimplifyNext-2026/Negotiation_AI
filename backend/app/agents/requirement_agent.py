import re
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

    if minimum and not maximum:
        policy.needs_max_budget = True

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
