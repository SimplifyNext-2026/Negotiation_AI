from datetime import datetime, timezone
import re

from backend.app.domain.living_condition import LivingConditionFact, LivingConditionField

HIGH, MEDIUM, LOW = 0.98, 0.84, 0.65
NUMBER_WORDS = {"one": 1, "a": 1, "two": 2, "twice": 2, "three": 3, "thrice": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10}


def extract_facts(listing_id: str, message_id: str, text: str, monthly_rent: int | None = None, verified_at: str | None = None) -> list[LivingConditionFact]:
    now = verified_at or datetime.now(timezone.utc).isoformat()
    clauses = [part.strip().casefold() for part in re.split(r"[.!?;\n]+", text) if part.strip()]
    facts = []
    extractors = (_cooking, _visitors, _utility, _laundry, _fridge, _bathroom, lambda clause: _deposit(clause, monthly_rent), _photo, _availability)
    for extractor in extractors:
        for clause in clauses:
            result = extractor(clause)
            if result is not None:
                field, value, normalized, confidence, follow_up, metadata = result
                facts.append(_fact(listing_id, field, value, normalized, message_id, confidence, now, follow_up, **metadata))
                break
    return facts


def _cooking(c):
    if not _has(c, "cooking", "cook", "요리"): return None
    if _has(c, "not allowed", "no cooking", "cannot cook", "can't cook", "안 됩니다", "안돼"): return _r(LivingConditionField.COOKING_ALLOWED, False, False, HIGH)
    if _has(c, "depends", "approval", "maybe", "not sure"): return _r(LivingConditionField.COOKING_ALLOWED, c, None, LOW, True)
    if "only light" in c: return _r(LivingConditionField.COOKING_ALLOWED, "Only light cooking", "LIGHT_COOKING_ONLY", MEDIUM, True)
    if _has(c, "allowed", "can cook", "okay", " ok", "light cooking", "가능"): return _r(LivingConditionField.COOKING_ALLOWED, True, True, HIGH)
    return None


def _visitors(c):
    if not _has(c, "visitor", "guest", "방문객"): return None
    if _has(c, "no visitor", "no guest", "not allowed", "cannot", "can't"): return _r(LivingConditionField.VISITORS_ALLOWED, False, False, HIGH)
    if _has(c, "depends", "approval", "maybe", "not sure"): return _r(LivingConditionField.VISITORS_ALLOWED, c, None, LOW, True)
    match = re.search(r"before\s*(\d{1,2})(?::(\d{2}))?\s*(am|pm)?", c)
    if match:
        hour, minute = int(match.group(1)), int(match.group(2) or 0)
        if match.group(3) == "pm" and hour != 12: hour += 12
        if match.group(3) == "am" and hour == 12: hour = 0
        return _r(LivingConditionField.VISITORS_ALLOWED, True, f"BEFORE_{hour:02d}_{minute:02d}", HIGH)
    if _has(c, "allowed", "fine", "okay", " ok", "가능"): return _r(LivingConditionField.VISITORS_ALLOWED, True, True, HIGH)
    return None


def _utility(c):
    if not _has(c, "utilit", "electricity"): return None
    if "included" in c: return _r(LivingConditionField.UTILITY_FEE, "included", "FIXED_INCLUDED", HIGH)
    match = re.search(r"utilit\w*[^.;]*?(?:between|from)\s*\$?\s*(\d[\d,]*)\s*(?:and|to|-)\s*\$?\s*(\d[\d,]*)", c)
    if match:
        values = [int(value.replace(",", "")) for value in match.groups()]
        return _r(LivingConditionField.UTILITY_FEE, values, "MONTHLY_RANGE", MEDIUM, True)
    amount = _number_after(c, r"utilit(?:y|ies)?(?:\s+fee)?", True)
    if amount is not None:
        approximate = _has(c, "around", "about", "usually", "approximately", "estimate")
        return _r(LivingConditionField.UTILITY_FEE, amount, "MONTHLY_ESTIMATE" if approximate else "MONTHLY_FIXED", MEDIUM if approximate else HIGH)
    if _has(c, "usage", "meter", "separate"): return _r(LivingConditionField.UTILITY_FEE, "usage-based" if "usage" in c else "separate", "USAGE_BASED", MEDIUM, True)
    return None


def _laundry(c):
    if not _has(c, "laundry", "washing machine"): return None
    if _has(c, "no washing machine", "cannot use", "not available"): return _r(LivingConditionField.LAUNDRY_FREQUENCY, "No washing machine", "NONE", HIGH)
    if _has(c, "depends", "approval", "not sure", "maybe"): return _r(LivingConditionField.LAUNDRY_FREQUENCY, c, None, LOW, True)
    if _has(c, "every day", "daily"): return _r(LivingConditionField.LAUNDRY_FREQUENCY, "Every day", "DAILY", HIGH)
    match = re.search(r"(?:(\d+)|(one|two|three|four|five|six|seven|eight|nine|ten|twice|thrice))\s*(?:times?\s*)?(?:a|per)?\s*week", c)
    if match:
        token = next(value for value in match.groups() if value)
        count = int(token) if token.isdigit() else NUMBER_WORDS[token]
        value = f"{count} times per week"
        return _r(LivingConditionField.LAUNDRY_FREQUENCY, value, value, HIGH)
    return None


def _fridge(c):
    if "fridge" not in c: return None
    if _has(c, "no fridge", "no space", "cannot use", "not available"): return _r(LivingConditionField.FRIDGE_USAGE, "No fridge space", "NONE", HIGH)
    if _has(c, "depends", "approval", "not sure", "maybe"): return _r(LivingConditionField.FRIDGE_USAGE, c, None, LOW, True)
    match = re.search(r"\b(half|one|a|\d+)\s+(?:of a\s+)?shelf", c)
    if match:
        value = f"{match.group(1)} shelf"
        return _r(LivingConditionField.FRIDGE_USAGE, value, value, HIGH)
    if _has(c, "space available", "can use", "usage available"): return _r(LivingConditionField.FRIDGE_USAGE, "available", "AVAILABLE", HIGH)
    return None


def _bathroom(c):
    if "bathroom" not in c and not re.search(r"share with .*other", c): return None
    if "private bathroom" in c: return _r(LivingConditionField.SHARED_BATHROOM_COUNT, 0, "PRIVATE", HIGH)
    if _has(c, "not sure", "unknown", "depends", "don't know"): return _r(LivingConditionField.SHARED_BATHROOM_COUNT, c, None, LOW, True)
    match = re.search(r"(?:shared by|share(?:d)? with)\s+(\d+|one|two|three|four|five|six|seven|eight|nine|ten)(?:\s+other)?", c)
    if match:
        count = _to_int(match.group(1))
        return _r(LivingConditionField.SHARED_BATHROOM_COUNT, count, count, HIGH)
    return None


def _deposit(c, monthly_rent):
    if "deposit" not in c: return None
    if _has(c, "depends", "not sure", "maybe", "to be discussed"): return _r(LivingConditionField.DEPOSIT_AMOUNT, c, None, LOW, True)
    match = re.search(r"deposit[^.;]*?\b(\d+|one|two|three|four|five|six)\s*months?\b", c)
    if match:
        months = _to_int(match.group(1)); amount = months * monthly_rent if monthly_rent is not None else None
        normalized = f"{months} months x S${monthly_rent}" if amount is not None else f"{months} months"
        return _r(LivingConditionField.DEPOSIT_AMOUNT, amount, normalized, HIGH, amount is None, deposit_basis_months=months, calculated_amount=amount, amount_is_calculated=amount is not None)
    amount = _number_after(c, "deposit", True)
    if amount is not None: return _r(LivingConditionField.DEPOSIT_AMOUNT, amount, amount, HIGH)
    return None


def _photo(c):
    if not _has(c, "photo", "picture"): return None
    if _has(c, "no recent", "no new", "not available", "don't have"): return _r(LivingConditionField.ADDITIONAL_PHOTO_STATUS, "NOT_AVAILABLE", "NOT_AVAILABLE", HIGH)
    if _has(c, "maybe", "perhaps", "not sure"): return _r(LivingConditionField.ADDITIONAL_PHOTO_STATUS, c, None, LOW, True)
    if re.search(r"(?:photo|picture)s?\s+later", c): return _r(LivingConditionField.ADDITIONAL_PHOTO_STATUS, "PROMISED", "PROMISED", MEDIUM, True)
    if _has(c, "will send", "send tonight", "send later", "newer room photo tonight"): return _r(LivingConditionField.ADDITIONAL_PHOTO_STATUS, "PROMISED", "PROMISED", HIGH)
    if _has(c, "here is", "attached", "photos are available", "photo is available", "latest room photo"): return _r(LivingConditionField.ADDITIONAL_PHOTO_STATUS, "AVAILABLE", "AVAILABLE", HIGH)
    return None


def _availability(c):
    if not _has(c, "available", "rented", "방 아직"): return None
    if _has(c, "photo", "fridge", "parking", "laundry", "washing machine") and not _has(c, "room", "listing"): return None
    if not _has(c, "room", "listing", "unit", "it has been rented", "no longer available", "yes, available", "yes available", "방 아직"): return None
    if _has(c, "rented", "no longer available", "not available"): return _r(LivingConditionField.AVAILABILITY, False, "UNAVAILABLE", HIGH)
    if _has(c, "should be", "probably", "maybe", "not sure"): return _r(LivingConditionField.AVAILABILITY, c, None, LOW, True)
    if _has(c, "still available", "available from", "yes, available", "yes available", "방 아직"): return _r(LivingConditionField.AVAILABILITY, True, "AVAILABLE_CONFIRMED", HIGH)
    return None


def _number_after(text, keyword, currency_preferred=False):
    match = re.search(rf"{keyword}\b([^.;]*)", text)
    if not match: return None
    tail = match.group(1)
    pattern = r"\$\s*(\d[\d,]*)" if currency_preferred and "$" in tail else r"(?:is|are|fee|costs?|about|around)?\s*\$?\s*(\d[\d,]*)"
    number = re.search(pattern, tail)
    return int(number.group(1).replace(",", "")) if number else None


def _to_int(value): return int(value) if value.isdigit() else NUMBER_WORDS[value]
def _has(text, *needles): return any(needle in text for needle in needles)
def _r(field, value, normalized, confidence, follow_up=False, **metadata): return field, value, normalized, confidence, follow_up, metadata


def _fact(listing_id, field, value, normalized_value, message_id, confidence, verified_at, needs_follow_up=False, **metadata):
    return LivingConditionFact(fact_id=f"FACT_{listing_id}_{field.value}", listing_id=listing_id, field=field, value=value, normalized_value=normalized_value, source_type="WHATSAPP_MESSAGE", source_message_id=message_id, confidence=confidence, verified_at=verified_at, needs_follow_up=needs_follow_up, **metadata)
