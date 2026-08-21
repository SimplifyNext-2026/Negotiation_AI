import csv
from pathlib import Path
from backend.app.domain.imports import CompanyListingImport
from backend.app.property.normalizer import normalize_consent, normalize_contact, normalize_listing
from backend.app.property.validator import validate_rows


def import_approved_csv(path: Path, permission_reference: str) -> dict:
    with path.open(newline="", encoding="utf-8-sig") as file:
        rows = list(csv.DictReader(file))

    valid_rows, errors = validate_rows(rows)
    import_id = "IMP_20260821_01"
    import_record = CompanyListingImport(
        import_id=import_id,
        source_type="COMPANY_APPROVED_CSV",
        company_name="Demo Company",
        received_at="2026-08-21T00:00:00Z",
        permission_reference=permission_reference,
        row_count=len(rows),
        valid_row_count=len(valid_rows),
        status="IMPORTED",
    )
    return {
        "import_record": import_record,
        "listings": [normalize_listing(row, import_id) for row in valid_rows],
        "contacts": [normalize_contact(row) for row in valid_rows],
        "consents": [normalize_consent(row) for row in valid_rows],
        "errors": errors,
        "raw_rows": valid_rows,
    }
