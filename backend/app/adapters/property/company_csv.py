from pathlib import Path
from backend.app.adapters.property.base import PropertySourceAdapter
from backend.app.property.csv_importer import import_approved_csv


class CompanyListingCsvAdapter(PropertySourceAdapter):
    def import_listings(self, path: Path, permission_reference: str) -> dict:
        return import_approved_csv(path, permission_reference)
