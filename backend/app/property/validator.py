import re
from urllib.parse import urlparse


REQUIRED_COLUMNS = {
    "listing_id",
    "listing_url",
    "title",
    "property_type",
    "room_type",
    "monthly_rent",
    "currency",
    "deposit_amount",
    "deposit_basis",
    "address_or_area",
    "nearest_mrt",
    "mrt_minutes",
    "available_from",
    "bedrooms",
    "bathrooms",
    "furnished",
    "photo_url_1",
    "photo_url_2",
    "photo_url_3",
    "contact_name",
    "contact_type",
    "contact_phone",
    "whatsapp_available",
    "contact_authorization_reference",
    "data_received_at",
}


def validate_rows(rows: list[dict[str, str]]) -> tuple[list[dict[str, str]], list[str]]:
    errors: list[str] = []
    if not rows:
        return [], ["CSV is empty"]

    missing = REQUIRED_COLUMNS - set(rows[0].keys())
    if missing:
        return [], [f"Missing required columns: {', '.join(sorted(missing))}"]

    seen: set[str] = set()
    valid: list[dict[str, str]] = []
    for index, row in enumerate(rows, start=2):
        listing_id = row.get("listing_id", "").strip()
        if not listing_id or listing_id in seen:
            errors.append(f"Row {index}: duplicate or missing listing_id")
            continue
        seen.add(listing_id)

        if not _is_url(row.get("listing_url", "")):
            errors.append(f"Row {index}: invalid listing_url")
            continue
        if not _is_positive_int(row.get("monthly_rent", "")):
            errors.append(f"Row {index}: invalid monthly_rent")
            continue
        if row.get("currency") != "SGD":
            errors.append(f"Row {index}: only SGD is supported in the demo")
            continue
        if not _is_positive_int(row.get("deposit_amount", "")):
            errors.append(f"Row {index}: invalid deposit_amount")
            continue
        if int(row["deposit_amount"]) == int(row["monthly_rent"]):
            errors.append(f"Row {index}: deposit may be confused with monthly rent")
            continue
        if not re.match(r"^\+65\d{8}$", row.get("contact_phone", "")):
            errors.append(f"Row {index}: invalid Singapore contact_phone")
            continue
        if not row.get("contact_authorization_reference", "").strip():
            errors.append(f"Row {index}: missing contact authorization reference")
            continue
        if not any(row.get(f"photo_url_{i}", "").strip() for i in range(1, 4)):
            errors.append(f"Row {index}: missing photo URL")
            continue
        valid.append(row)
    return valid, errors


def _is_url(value: str) -> bool:
    parsed = urlparse(value)
    return parsed.scheme in {"http", "https"} and bool(parsed.netloc)


def _is_positive_int(value: str) -> bool:
    try:
        return int(value) > 0
    except ValueError:
        return False
