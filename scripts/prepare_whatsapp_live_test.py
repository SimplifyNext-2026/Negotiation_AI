import csv
import os
import re
from datetime import datetime, timezone
from pathlib import Path

from dotenv import dotenv_values


PROJECT_ROOT = Path(__file__).resolve().parents[1]
SOURCE_CSV = PROJECT_ROOT / "data" / "approved_listings.csv"
OUTPUT_CSV = PROJECT_ROOT / "data" / "local" / "whatsapp_live_test.csv"


def main() -> None:
    listing_id = _configured("WHATSAPP_LIVE_TEST_LISTING_ID").strip()
    recipient = _configured("WHATSAPP_LIVE_TEST_RECIPIENT").strip()
    normalized_recipient = "+" + re.sub(r"\D", "", recipient)

    if not listing_id:
        raise SystemExit("WHATSAPP_LIVE_TEST_LISTING_ID is required")
    if not re.fullmatch(r"\+65\d{8}", normalized_recipient):
        raise SystemExit(
            "WHATSAPP_LIVE_TEST_RECIPIENT must be a Singapore number in E.164 format"
        )

    with SOURCE_CSV.open(encoding="utf-8", newline="") as source:
        reader = csv.DictReader(source)
        fieldnames = reader.fieldnames
        selected = next(
            (dict(row) for row in reader if row.get("listing_id") == listing_id),
            None,
        )

    if selected is None or fieldnames is None:
        raise SystemExit("Configured live-test listing was not found")

    selected.update(
        {
            "contact_name": "Self-consented live test recipient",
            "contact_phone": normalized_recipient,
            "whatsapp_available": "true",
            "contact_authorization_reference": "self-consent-whatsapp-live-validation",
            "data_received_at": datetime.now(timezone.utc).isoformat(),
        }
    )

    OUTPUT_CSV.parent.mkdir(parents=True, exist_ok=True)
    with OUTPUT_CSV.open("w", encoding="utf-8", newline="") as destination:
        writer = csv.DictWriter(destination, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerow(selected)

    print(f"Prepared ignored live-test CSV for listing {listing_id}: {OUTPUT_CSV}")
    print("Delete this file immediately after validation.")


def _configured(name: str) -> str:
    environment_value = os.getenv(name)
    if environment_value is not None:
        return environment_value
    file_value = dotenv_values(PROJECT_ROOT / ".env").get(name)
    return str(file_value) if file_value is not None else ""


if __name__ == "__main__":
    main()
