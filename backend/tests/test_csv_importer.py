from pathlib import Path
import csv

from backend.app.property.csv_importer import import_approved_csv


def test_seed_csv_imports_approved_listings():
    path = Path(__file__).resolve().parents[2] / "data" / "approved_listings.csv"
    result = import_approved_csv(path, "company-approval-seed")

    assert result["import_record"].row_count == 50
    assert len(result["listings"]) == 50
    assert len(result["contacts"]) == 50
    assert len(result["consents"]) == 50


def test_csv_importer_reports_structured_row_errors_and_keeps_valid_rows(tmp_path: Path):
    seed_path = Path(__file__).resolve().parents[2] / "data" / "approved_listings.csv"
    with seed_path.open(newline="", encoding="utf-8-sig") as file:
        reader = csv.DictReader(file)
        valid_row = next(reader)
        duplicate = dict(valid_row)
        invalid_messaging = dict(valid_row, listing_id="CSV_BAD_CONTACT", messaging_available="sometimes")
        missing_authorization = dict(
            valid_row,
            listing_id="CSV_NO_AUTH",
            contact_authorization_reference="",
        )
        invalid_optional = dict(
            valid_row,
            listing_id="CSV_BAD_OPTIONAL",
            cooking_allowed="sometimes",
            shared_bathroom_count="many",
            additional_photo_url="not-a-url",
        )
        confused_deposit = dict(
            valid_row,
            listing_id="CSV_BAD_DEPOSIT",
            deposit_amount=valid_row["monthly_rent"],
        )
        invalid_photo = dict(
            valid_row,
            listing_id="CSV_BAD_PHOTO",
            photo_url_1="not-a-url",
            photo_url_2="",
            photo_url_3="",
        )
        rows = [
            valid_row,
            duplicate,
            invalid_messaging,
            missing_authorization,
            invalid_optional,
            confused_deposit,
            invalid_photo,
        ]
        fieldnames = reader.fieldnames

    path = tmp_path / "partial.csv"
    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)

    result = import_approved_csv(path, "company-approval-seed")

    assert result["import_record"].row_count == len(rows)
    assert result["import_record"].valid_row_count == 1
    assert len(result["listings"]) == 1
    error_codes = {error.code for error in result["errors"]}
    assert {
        "duplicate_listing_id",
        "invalid_boolean",
        "missing_authorization",
        "invalid_optional_boolean",
        "invalid_optional_int",
        "invalid_optional_url",
        "rent_deposit_confusion",
        "invalid_photo_url",
        "missing_photo_url",
    } <= error_codes
    assert all(error.row_number >= 2 for error in result["errors"])
    assert all(error.field for error in result["errors"])
