from pathlib import Path
from backend.app.property.csv_importer import import_approved_csv


def test_seed_csv_imports_approved_listings():
    path = Path(__file__).resolve().parents[2] / "data" / "approved_listings.csv"
    result = import_approved_csv(path, "company-approval-seed")

    assert result["import_record"].row_count == 50
    assert len(result["listings"]) == 50
    assert len(result["contacts"]) == 50
    assert len(result["consents"]) == 50
