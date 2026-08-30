from dataclasses import dataclass
from datetime import date, datetime
from typing import Any, Mapping

from backend.app.domain.listing import Listing, ListingState
from backend.app.domain.living_condition import (
    LivingConditionFact,
    LivingConditionField,
)
from backend.app.domain.search_policy import UserSearchPolicy


@dataclass(frozen=True)
class PolicyMatch:
    eligible: bool
    confirmed_fields: tuple[str, ...] = ()
    verification_fields: tuple[str, ...] = ()


def evaluate_policy_match(
    listing: Listing,
    policy: UserSearchPolicy,
    *,
    raw_row: Mapping[str, str] | None = None,
    facts: list[LivingConditionFact] | None = None,
) -> PolicyMatch:
    """Evaluate hard constraints without treating missing facts as confirmed."""
    confirmed: list[str] = []
    verify: list[str] = []
    raw = raw_row or {}
    latest = _latest_facts(facts or [])

    if listing.state in {ListingState.NOT_AVAILABLE, ListingState.ARCHIVED, ListingState.INVALID_DATA}:
        return PolicyMatch(False)

    if policy.rent.min_monthly is not None:
        if listing.monthly_rent < policy.rent.min_monthly:
            return PolicyMatch(False)
        confirmed.append("minimum rent")
    if policy.rent.max_monthly is not None:
        if listing.monthly_rent > policy.rent.max_monthly:
            return PolicyMatch(False)
        confirmed.append("maximum rent")
    if policy.area.names and not _matches_area(listing, policy.area.names):
        return PolicyMatch(False)
    if policy.area.names:
        confirmed.append("area")
    if policy.area.mrt_names:
        nearest = listing.nearest_mrt.casefold()
        if not any(name.casefold() in nearest for name in policy.area.mrt_names):
            return PolicyMatch(False)
        confirmed.append("MRT station")
    if policy.area.max_mrt_minutes is not None:
        if listing.mrt_minutes is None:
            verify.append("MRT walking time")
        elif listing.mrt_minutes > policy.area.max_mrt_minutes:
            return PolicyMatch(False)
        else:
            confirmed.append("MRT walking time")
    if policy.room_type is not None:
        if _enum_text(listing.room_type) != policy.room_type:
            return PolicyMatch(False)
        confirmed.append("room type")

    if policy.move_in_date is not None:
        available = _available_by(listing.available_from, policy.move_in_date)
        result = _apply_optional_constraint(available, "move-in date", confirmed, verify)
        if result is False:
            return PolicyMatch(False)
    if policy.lease_duration_months is not None:
        # The approved CSV does not currently carry a minimum-lease field, so
        # this requirement must be verified during outreach instead of guessed.
        verify.append("lease duration")

    constraints = policy.hard_constraints
    checks: list[tuple[Any, Any, str]] = [
        (
            _living_boolean(latest, LivingConditionField.COOKING_ALLOWED, raw.get("cooking_allowed")),
            constraints.cooking_allowed,
            "cooking",
        ),
        (
            _living_boolean(latest, LivingConditionField.VISITORS_ALLOWED, raw.get("visitors_allowed")),
            constraints.visitors_allowed,
            "visitors",
        ),
        (_listing_furnished(listing.furnished), constraints.furnished, "furnishing"),
    ]
    for actual, required, label in checks:
        if required is None:
            continue
        if actual is None:
            verify.append(label)
        elif actual != required:
            return PolicyMatch(False)
        else:
            confirmed.append(label)

    numeric_checks = [
        (listing.bedrooms, constraints.min_bedrooms, "bedrooms"),
        (listing.bathrooms, constraints.min_bathrooms, "bathrooms"),
    ]
    for actual, minimum, label in numeric_checks:
        if minimum is None:
            continue
        if actual is None:
            verify.append(label)
        elif actual < minimum:
            return PolicyMatch(False)
        else:
            confirmed.append(label)

    return PolicyMatch(True, tuple(confirmed), tuple(verify))


def resolved_living_boolean(
    field: LivingConditionField,
    raw_row: Mapping[str, str] | None,
    facts: list[LivingConditionFact] | None,
) -> bool | None:
    raw_key = {
        LivingConditionField.COOKING_ALLOWED: "cooking_allowed",
        LivingConditionField.VISITORS_ALLOWED: "visitors_allowed",
        LivingConditionField.AVAILABILITY: "availability",
    }.get(field)
    latest = _latest_facts(facts or [])
    return _living_boolean(latest, field, (raw_row or {}).get(raw_key or ""))


def known_information_count(
    listing: Listing,
    raw_row: Mapping[str, str] | None,
    facts: list[LivingConditionFact] | None,
) -> int:
    raw = raw_row or {}
    latest = _latest_facts(facts or [])
    values = [
        _living_boolean(latest, LivingConditionField.COOKING_ALLOWED, raw.get("cooking_allowed")),
        _living_boolean(latest, LivingConditionField.VISITORS_ALLOWED, raw.get("visitors_allowed")),
        _fact_or_raw(latest, LivingConditionField.UTILITY_FEE, raw.get("utility_fee")),
        _fact_or_raw(latest, LivingConditionField.LAUNDRY_FREQUENCY, raw.get("laundry_frequency")),
        _fact_or_raw(latest, LivingConditionField.FRIDGE_USAGE, raw.get("fridge_usage")),
        _fact_or_raw(latest, LivingConditionField.SHARED_BATHROOM_COUNT, raw.get("shared_bathroom_count")),
        listing.deposit.amount,
        _fact_or_raw(latest, LivingConditionField.ADDITIONAL_PHOTO_STATUS, raw.get("additional_photo_url")),
    ]
    return sum(value is not None and str(value).strip() != "" for value in values)


def _matches_area(listing: Listing, area_names: list[str]) -> bool:
    haystack = f"{listing.address} {listing.nearest_mrt} {listing.title}".casefold()
    return any(area.casefold() in haystack for area in area_names)


def _latest_facts(
    facts: list[LivingConditionFact],
) -> dict[LivingConditionField, LivingConditionFact]:
    latest: dict[LivingConditionField, LivingConditionFact] = {}
    for fact in sorted(facts, key=lambda item: item.verified_at):
        latest[fact.field] = fact
    return latest


def _fact_or_raw(
    facts: Mapping[LivingConditionField, LivingConditionFact],
    field: LivingConditionField,
    raw_value: Any,
) -> Any:
    fact = facts.get(field)
    if fact is not None:
        return fact.normalized_value if fact.normalized_value is not None else fact.value
    return raw_value


def _living_boolean(
    facts: Mapping[LivingConditionField, LivingConditionFact],
    field: LivingConditionField,
    raw_value: Any,
) -> bool | None:
    fact = facts.get(field)
    if fact is not None:
        fact_value = _as_boolean(fact.value)
        if fact_value is not None:
            return fact_value
        normalized = _as_boolean(fact.normalized_value)
        if normalized is not None:
            return normalized
    return _as_boolean(raw_value)


def _as_boolean(value: Any) -> bool | None:
    if isinstance(value, bool):
        return value
    if value is None:
        return None
    normalized = str(value).strip().casefold()
    if normalized in {"true", "yes", "allowed", "available", "confirmed", "1"}:
        return True
    if normalized in {"false", "no", "not allowed", "unavailable", "not_available", "0"}:
        return False
    return None


def _listing_furnished(value: str | None) -> bool | None:
    if value is None or not value.strip():
        return None
    normalized = value.strip().casefold()
    if "unfurnished" in normalized:
        return False
    if "furnished" in normalized:
        return True
    return None


def _enum_text(value: Any) -> str:
    return str(getattr(value, "value", value)).strip().upper().replace(" ", "_")


def _available_by(listing_value: str | None, requested_value: str | None) -> bool | None:
    if requested_value is None:
        return True
    if listing_value is None:
        return None
    try:
        listing_date = date.fromisoformat(listing_value)
    except ValueError:
        return None
    requested_date = _parse_requested_date(requested_value, listing_date.year)
    if requested_date is None:
        return None
    return listing_date <= requested_date


def _parse_requested_date(value: str, default_year: int) -> date | None:
    try:
        return date.fromisoformat(value)
    except ValueError:
        pass
    for fmt in ("%d %B %Y", "%B %d %Y", "%B %Y", "%d %B", "%B %d", "%B"):
        candidate = value if "%Y" in fmt else f"{value} {default_year}"
        candidate_fmt = fmt if "%Y" in fmt else f"{fmt} %Y"
        try:
            return datetime.strptime(candidate, candidate_fmt).date()
        except ValueError:
            continue
    return None


def _apply_optional_constraint(
    actual: bool | None,
    label: str,
    confirmed: list[str],
    verify: list[str],
) -> bool | None:
    if actual is None:
        verify.append(label)
    elif actual:
        confirmed.append(label)
    return actual
