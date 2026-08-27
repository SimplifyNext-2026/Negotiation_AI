import re
from urllib.parse import urlparse

from backend.app.domain.validation import RowValidationError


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

OPTIONAL_BOOLEAN_COLUMNS = {
    "cooking_allowed",
    "visitors_allowed",
}

OPTIONAL_INT_COLUMNS = {
    "utility_fee",
    "shared_bathroom_count",
}

OPTIONAL_URL_COLUMNS = {
    "additional_photo_url",
}

OPTIONAL_TEXT_COLUMNS = {
    "laundry_frequency",
    "fridge_usage",
}


def validate_rows(
    rows: list[dict[str, str]],
) -> tuple[list[dict[str, str]], list[RowValidationError]]:
    errors: list[RowValidationError] = []
    if not rows:
        return [], [_error(1, "__file__", "empty_csv", "CSV is empty")]

    missing = REQUIRED_COLUMNS - set(rows[0].keys())
    if missing:
        return [], [
            _error(
                1,
                column,
                "missing_required_column",
                f"Missing required column: {column}",
            )
            for column in sorted(missing)
        ]

    seen: set[str] = set()
    valid: list[dict[str, str]] = []
    for index, row in enumerate(rows, start=2):
        row_errors = _validate_row(index, row, seen)
        listing_id = row.get("listing_id", "").strip()
        if listing_id:
            seen.add(listing_id)
        if row_errors:
            errors.extend(row_errors)
            continue
        valid.append(row)
    return valid, errors


def _validate_row(
    row_number: int,
    row: dict[str, str],
    seen: set[str],
) -> list[RowValidationError]:
    errors: list[RowValidationError] = []
    listing_id = row.get("listing_id", "").strip()
    if not listing_id:
        errors.append(_error(row_number, "listing_id", "missing_listing_id", "Missing listing_id"))
    elif listing_id in seen:
        errors.append(_error(row_number, "listing_id", "duplicate_listing_id", "Duplicate listing_id"))

    if not _is_url(row.get("listing_url", "")):
        errors.append(_error(row_number, "listing_url", "invalid_url", "Invalid listing URL"))
    if not _is_positive_int(row.get("monthly_rent", "")):
        errors.append(_error(row_number, "monthly_rent", "invalid_positive_int", "Monthly rent must be a positive integer"))
    if row.get("currency") != "SGD":
        errors.append(_error(row_number, "currency", "unsupported_currency", "Only SGD is supported in the demo"))
    if not _is_positive_int(row.get("deposit_amount", "")):
        errors.append(_error(row_number, "deposit_amount", "invalid_positive_int", "Deposit amount must be a positive integer"))
    elif _is_positive_int(row.get("monthly_rent", "")):
        rent = int(row["monthly_rent"])
        deposit = int(row["deposit_amount"])
        basis = row.get("deposit_basis", "").casefold()
        if deposit == rent or ("2" in basis and deposit != rent * 2):
            errors.append(_error(row_number, "deposit_amount", "rent_deposit_confusion", "Deposit amount does not match the declared deposit basis"))
    if not re.match(r"^\+65\d{8}$", row.get("contact_phone", "")):
        errors.append(_error(row_number, "contact_phone", "invalid_phone", "Contact phone must be a Singapore WhatsApp number"))
    if row.get("whatsapp_available", "").casefold() not in {"true", "false"}:
        errors.append(_error(row_number, "whatsapp_available", "invalid_boolean", "WhatsApp availability must be true or false"))
    if not row.get("contact_authorization_reference", "").strip():
        errors.append(_error(row_number, "contact_authorization_reference", "missing_authorization", "Missing contact authorization reference"))

    photo_errors = _validate_photo_urls(row_number, row)
    errors.extend(photo_errors)
    errors.extend(_validate_optional_fields(row_number, row))
    return errors


def _validate_photo_urls(row_number: int, row: dict[str, str]) -> list[RowValidationError]:
    errors: list[RowValidationError] = []
    valid_photos = 0
    for field in ["photo_url_1", "photo_url_2", "photo_url_3"]:
        value = row.get(field, "").strip()
        if not value:
            continue
        if _is_url(value):
            valid_photos += 1
        else:
            errors.append(_error(row_number, field, "invalid_photo_url", "Photo URL must be http or https"))
    if valid_photos == 0:
        errors.append(_error(row_number, "photo_url_1", "missing_photo_url", "At least one valid photo URL is required"))
    return errors


def _validate_optional_fields(row_number: int, row: dict[str, str]) -> list[RowValidationError]:
    errors: list[RowValidationError] = []
    for field in OPTIONAL_BOOLEAN_COLUMNS:
        value = row.get(field, "").strip()
        if value and value.casefold() not in {"true", "false", "yes", "no", "allowed", "not allowed"}:
            errors.append(_error(row_number, field, "invalid_optional_boolean", "Optional boolean field is malformed"))
    for field in OPTIONAL_INT_COLUMNS:
        value = row.get(field, "").strip()
        if value and not _is_positive_int(value):
            errors.append(_error(row_number, field, "invalid_optional_int", "Optional integer field is malformed"))
    for field in OPTIONAL_URL_COLUMNS:
        value = row.get(field, "").strip()
        if value and not _is_url(value):
            errors.append(_error(row_number, field, "invalid_optional_url", "Optional URL field is malformed"))
    for field in OPTIONAL_TEXT_COLUMNS:
        value = row.get(field, "")
        if "\n" in value or "\r" in value:
            errors.append(_error(row_number, field, "invalid_optional_text", "Optional text field must be one line"))
    return errors


def _error(row_number: int, field: str, code: str, message: str) -> RowValidationError:
    return RowValidationError(
        row_number=row_number,
        field=field,
        code=code,
        message=message,
    )


def _is_url(value: str) -> bool:
    parsed = urlparse(value.strip())
    return parsed.scheme in {"http", "https"} and bool(parsed.netloc)


def _is_positive_int(value: str) -> bool:
    try:
        return int(value) > 0
    except (TypeError, ValueError):
        return False
