from datetime import datetime, timezone
import re
from backend.app.domain.living_condition import LivingConditionFact, LivingConditionField


def extract_facts(listing_id: str, message_id: str, text: str, monthly_rent: int | None = None) -> list[LivingConditionFact]:
    lower = text.lower()
    now = datetime.now(timezone.utc).isoformat()
    facts: list[LivingConditionFact] = []

    if "cooking" in lower and any(word in lower for word in ["ok", "okay", "allowed", "can"]):
        facts.append(_fact(listing_id, LivingConditionField.COOKING_ALLOWED, True, True, message_id, 0.99, now))
    if "visitor" in lower and any(word in lower for word in ["fine", "allowed", "ok", "okay"]):
        normalized = "BEFORE_22_00" if "10pm" in lower else True
        facts.append(_fact(listing_id, LivingConditionField.VISITORS_ALLOWED, True, normalized, message_id, 0.96, now))
    if "utilit" in lower:
        amount = _first_amount(lower)
        facts.append(_fact(listing_id, LivingConditionField.UTILITY_FEE, amount, "MONTHLY_ESTIMATE", message_id, 0.88, now, amount is None))
    if "laundry" in lower:
        value = "2 times per week" if "twice" in lower else "unknown frequency"
        facts.append(_fact(listing_id, LivingConditionField.LAUNDRY_FREQUENCY, value, value, message_id, 0.9, now, value.startswith("unknown")))
    if "fridge" in lower:
        value = "one shelf" if "one shelf" in lower else "available"
        facts.append(_fact(listing_id, LivingConditionField.FRIDGE_USAGE, value, value, message_id, 0.96, now))
    if "bathroom" in lower:
        people = _people_count(lower)
        facts.append(_fact(listing_id, LivingConditionField.SHARED_BATHROOM_COUNT, people, people, message_id, 0.99, now, people is None))
    if "deposit" in lower:
        amount = monthly_rent * 2 if monthly_rent and "two month" in lower else _first_amount(lower)
        normalized = f"2 months x S${monthly_rent}" if monthly_rent and "two month" in lower else amount
        facts.append(_fact(listing_id, LivingConditionField.DEPOSIT_AMOUNT, amount, normalized, message_id, 0.95, now, amount is None))
    if "photo" in lower and any(word in lower for word in ["tonight", "send", "newer", "recent"]):
        facts.append(_fact(listing_id, LivingConditionField.ADDITIONAL_PHOTO_STATUS, "PROMISED", "PROMISED", message_id, 0.92, now, True))
    if "available" in lower or "still avail" in lower:
        facts.append(_fact(listing_id, LivingConditionField.AVAILABILITY, True, "AVAILABLE_CONFIRMED", message_id, 0.9, now))

    return facts


def _fact(
    listing_id: str,
    field: LivingConditionField,
    value,
    normalized_value,
    message_id: str,
    confidence: float,
    verified_at: str,
    needs_follow_up: bool = False,
) -> LivingConditionFact:
    return LivingConditionFact(
        fact_id=f"FACT_{listing_id}_{field.value}",
        listing_id=listing_id,
        field=field,
        value=value,
        normalized_value=normalized_value,
        source_type="WHATSAPP_MESSAGE",
        source_message_id=message_id,
        confidence=confidence,
        verified_at=verified_at,
        needs_follow_up=needs_follow_up,
    )


def _first_amount(text: str) -> int | None:
    match = re.search(r"\$?\s*([0-9,]+)", text)
    return int(match.group(1).replace(",", "")) if match else None


def _people_count(text: str) -> int | None:
    match = re.search(r"shared by\s+([0-9]+)", text)
    return int(match.group(1)) if match else None
