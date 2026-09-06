from collections.abc import Callable, Iterable, Mapping
from typing import Any

from backend.app.domain.contact import Contact
from backend.app.domain.listing import Listing, ListingCard, ListingState
from backend.app.domain.living_condition import (
    LivingConditionFact,
    LivingConditionField,
)
from backend.app.domain.outreach import OutreachSession, OutreachStatus


UNKNOWN_FACT = "Unknown"
ANSWER_TOTAL = 8


def build_listing_cards(
    listings: Iterable[Listing],
    *,
    raw_rows: Mapping[str, dict[str, str]],
    contacts: Mapping[str, Contact],
    facts: Mapping[str, list[LivingConditionFact]],
    outreach: Mapping[str, OutreachSession],
) -> list[ListingCard]:
    return [
        build_listing_card(
            listing,
            rank=rank,
            raw_row=raw_rows.get(listing.listing_id, {}),
            contact=contacts.get(listing.listing_id),
            facts=facts.get(listing.listing_id, []),
            outreach=outreach.get(listing.listing_id),
        )
        for rank, listing in enumerate(listings, start=1)
    ]


def build_listing_card(
    listing: Listing,
    *,
    rank: int,
    raw_row: Mapping[str, str],
    contact: Contact | None,
    facts: list[LivingConditionFact],
    outreach: OutreachSession | None,
) -> ListingCard:
    latest_facts = _latest_facts(facts)
    cooking = _fact_value(
        latest_facts,
        LivingConditionField.COOKING_ALLOWED,
        raw_row.get("cooking_allowed"),
        _format_allowed,
    )
    visitors = _fact_value(
        latest_facts,
        LivingConditionField.VISITORS_ALLOWED,
        raw_row.get("visitors_allowed"),
        _format_visitors,
    )
    utility = _fact_value(
        latest_facts,
        LivingConditionField.UTILITY_FEE,
        raw_row.get("utility_fee"),
        _format_utility,
        prefer_normalized=False,
    )
    utility_fact = latest_facts.get(LivingConditionField.UTILITY_FEE)
    if utility_fact and utility_fact.auto_follow_up_pending:
        utility = "Estimate requested automatically"
    elif utility_fact and utility_fact.normalized_value == "MONTHLY_ESTIMATE":
        utility = f"~{utility} (estimate)"
    laundry = _fact_value(
        latest_facts,
        LivingConditionField.LAUNDRY_FREQUENCY,
        raw_row.get("laundry_frequency"),
        _format_text,
    )
    fridge = _fact_value(
        latest_facts,
        LivingConditionField.FRIDGE_USAGE,
        raw_row.get("fridge_usage"),
        _format_enum_text,
    )
    shared_bathroom = _fact_value(
        latest_facts,
        LivingConditionField.SHARED_BATHROOM_COUNT,
        raw_row.get("shared_bathroom_count"),
        _format_shared_bathroom,
    )
    photos_status = _fact_value(
        latest_facts,
        LivingConditionField.ADDITIONAL_PHOTO_STATUS,
        raw_row.get("additional_photo_url"),
        _format_photo_status,
    )
    contact_name = contact.name.strip() if contact and contact.name.strip() else UNKNOWN_FACT

    answer_values = [
        cooking,
        visitors,
        utility,
        laundry,
        fridge,
        shared_bathroom,
        photos_status,
        contact_name,
    ]
    status_label = _status_label(listing, outreach)
    filter_tags = _filter_tags(listing, status_label, latest_facts)

    return ListingCard(
        rank=rank,
        listing_id=listing.listing_id,
        title=listing.title,
        source_url=str(listing.source_url),
        photo=str(listing.photos[0]) if listing.photos else None,
        monthly_rent=listing.monthly_rent,
        currency=listing.currency,
        deposit_amount=listing.deposit.amount,
        deposit_basis=_format_enum_text(listing.deposit.basis),
        address=listing.address,
        nearest_mrt=listing.nearest_mrt,
        mrt_minutes=listing.mrt_minutes,
        room_type=_format_enum_text(listing.room_type),
        bathrooms=listing.bathrooms,
        cooking=cooking,
        visitors=visitors,
        utility=utility,
        laundry=laundry,
        fridge=fridge,
        shared_bathroom=shared_bathroom,
        photos_status=photos_status,
        contact_name=contact_name,
        answer_progress=sum(value != UNKNOWN_FACT for value in answer_values),
        answer_total=ANSWER_TOTAL,
        last_updated=_last_updated(listing, outreach, latest_facts),
        status_label=status_label,
        filter_tags=filter_tags,
        score=listing.score,
        reasons=list(listing.ranking_reasons),
    )


def _latest_facts(
    facts: list[LivingConditionFact],
) -> dict[LivingConditionField, LivingConditionFact]:
    latest: dict[LivingConditionField, LivingConditionFact] = {}
    for fact in sorted(facts, key=lambda item: item.verified_at):
        latest[fact.field] = fact
    return latest


def _fact_value(
    facts: Mapping[LivingConditionField, LivingConditionFact],
    field: LivingConditionField,
    raw_value: Any,
    formatter: Callable[[Any], str],
    *,
    prefer_normalized: bool = True,
) -> str:
    fact = facts.get(field)
    if fact is not None:
        value = (
            fact.normalized_value
            if prefer_normalized and fact.normalized_value is not None
            else fact.value
        )
        formatted = formatter(value)
        if formatted != UNKNOWN_FACT:
            return formatted
    return formatter(raw_value)


def _format_allowed(value: Any) -> str:
    if isinstance(value, bool):
        return "Allowed" if value else "Not allowed"
    text = _clean(value)
    if text is None:
        return UNKNOWN_FACT
    if text.casefold() in {"true", "yes", "allowed", "ok", "okay"}:
        return "Allowed"
    if text.casefold() in {"false", "no", "not allowed"}:
        return "Not allowed"
    return _format_enum_text(text)


def _format_visitors(value: Any) -> str:
    text = _clean(value)
    if text and text.casefold() == "before_22_00":
        return "Before 10pm"
    return _format_allowed(value)


def _format_utility(value: Any) -> str:
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return f"S${value:g}/month"
    text = _clean(value)
    if text is None:
        return UNKNOWN_FACT
    if text.replace(",", "").isdigit():
        return f"S${int(text.replace(',', ''))}/month"
    return text


def _format_text(value: Any) -> str:
    return _clean(value) or UNKNOWN_FACT


def _format_enum_text(value: Any) -> str:
    text = _clean(value)
    if text is None:
        return UNKNOWN_FACT
    return text.replace("_", " ").strip().capitalize()


def _format_shared_bathroom(value: Any) -> str:
    if isinstance(value, int):
        return f"Shared by {value} people"
    text = _clean(value)
    if text is None:
        return UNKNOWN_FACT
    if text.isdigit():
        return f"Shared by {text} people"
    return text


def _format_photo_status(value: Any) -> str:
    text = _clean(value)
    if text is None:
        return UNKNOWN_FACT
    if text.casefold() == "promised":
        return "Additional photo promised"
    if text.startswith(("http://", "https://")):
        return "Additional photo available"
    return _format_enum_text(text)


def _clean(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _status_label(
    listing: Listing,
    outreach: OutreachSession | None,
) -> str:
    if outreach is not None:
        if outreach.status == OutreachStatus.REPLIED:
            return _listing_state_label(listing)
        labels = {
            OutreachStatus.READY: "Outreach ready",
            OutreachStatus.CONTACTING: "Contacting",
            OutreachStatus.WAITING_FOR_REPLY: "Waiting for reply",
            OutreachStatus.REPLIED: "Information received",
            OutreachStatus.FOLLOW_UP_REQUIRED: "Needs user review",
            OutreachStatus.NO_CONSENT: "No consent",
            OutreachStatus.FAILED: "Outreach failed",
        }
        return labels[outreach.status]

    return _listing_state_label(listing)


def _listing_state_label(listing: Listing) -> str:
    labels = {
        ListingState.MATCHED: "Matches",
        ListingState.OUTREACH_READY: "Outreach ready",
        ListingState.CONTACTING: "Contacting",
        ListingState.WAITING_FOR_REPLY: "Waiting for reply",
        ListingState.PARTIALLY_CONFIRMED: "Partially confirmed",
        ListingState.INFORMATION_COMPLETE: "Information complete",
        ListingState.AVAILABLE_CONFIRMED: "Available confirmed",
        ListingState.USER_REVIEW: "Needs user review",
        ListingState.NOT_AVAILABLE: "Not available",
    }
    return labels.get(listing.state, listing.state.value.replace("_", " ").title())


def _filter_tags(
    listing: Listing,
    status_label: str,
    facts: Mapping[LivingConditionField, LivingConditionFact],
) -> list[str]:
    tags: list[str] = []
    if listing.state == ListingState.MATCHED:
        tags.append("Matches")
    if status_label not in tags:
        tags.append(status_label)

    availability = facts.get(LivingConditionField.AVAILABILITY)
    if availability and availability.normalized_value == "AVAILABLE_CONFIRMED":
        tags.append("Available confirmed")
    if any(fact.needs_follow_up and not fact.auto_follow_up_pending for fact in facts.values()):
        tags.append("Needs user review")
    return tags


def _last_updated(
    listing: Listing,
    outreach: OutreachSession | None,
    facts: Mapping[LivingConditionField, LivingConditionFact],
) -> str:
    timestamps = [
        value
        for value in [
            listing.last_verified_at,
            outreach.last_message_at if outreach else None,
            *(fact.verified_at for fact in facts.values()),
        ]
        if value
    ]
    return max(timestamps) if timestamps else UNKNOWN_FACT
