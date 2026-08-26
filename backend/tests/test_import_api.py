import csv
from pathlib import Path

from fastapi.testclient import TestClient

from backend.app.api import imports as imports_api
from backend.app.config import Settings
from backend.app.main import app
from backend.app.persistence.database import store


client = TestClient(app)


def setup_function() -> None:
    store.reset()


def teardown_function() -> None:
    store.reset()


def test_seed_import_returns_complete_approved_csv_summary() -> None:
    response = client.post("/api/imports/seed")

    assert response.status_code == 200
    body = response.json()
    assert body == {
        "status": "ready",
        "import_id": "IMP_20260821_01",
        "row_count": 50,
        "valid_row_count": 50,
        "invalid_row_count": 0,
        "listing_count": 50,
        "contact_count": 50,
        "consent_count": 50,
        "consents_attached": True,
        "validation_errors": [],
    }
    assert len(store.listings) == 50
    assert len(store.contacts) == 50
    assert len(store.consents) == 50


def test_seed_import_is_idempotent() -> None:
    assert client.post("/api/imports/seed").status_code == 200
    second = client.post("/api/imports/seed")

    assert second.status_code == 200
    assert second.json()["listing_count"] == 50
    assert len(store.listings) == 50
    assert len(store.contacts) == 50
    assert len(store.consents) == 50


def test_seed_import_reports_missing_csv(
    tmp_path: Path, monkeypatch: object
) -> None:
    monkeypatch.setattr(  # type: ignore[attr-defined]
        imports_api,
        "settings",
        Settings(data_dir=tmp_path, default_csv="missing.csv"),
    )

    response = client.post("/api/imports/seed")

    assert response.status_code == 500
    assert response.json()["detail"] == (
        "Approved listing CSV was not found on the backend"
    )


def test_seed_import_reports_csv_with_no_valid_rows(
    tmp_path: Path, monkeypatch: object
) -> None:
    invalid_csv = tmp_path / "invalid.csv"
    invalid_csv.write_text("listing_id\nCSV_001\n", encoding="utf-8")
    monkeypatch.setattr(  # type: ignore[attr-defined]
        imports_api,
        "settings",
        Settings(data_dir=tmp_path, default_csv=invalid_csv.name),
    )

    response = client.post("/api/imports/seed")

    assert response.status_code == 422
    detail = response.json()["detail"]
    assert detail["message"] == "Approved listing CSV contained no valid listings"
    assert detail["validation_errors"]


def test_seed_import_reports_partial_import(
    tmp_path: Path, monkeypatch: object
) -> None:
    seed_csv = Path(__file__).resolve().parents[2] / "data" / "approved_listings.csv"
    with seed_csv.open(newline="", encoding="utf-8-sig") as source:
        reader = csv.DictReader(source)
        first_row = next(reader)
        fieldnames = reader.fieldnames

    partial_csv = tmp_path / "partial.csv"
    with partial_csv.open("w", newline="", encoding="utf-8") as destination:
        writer = csv.DictWriter(destination, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerow(first_row)
        writer.writerow(first_row)

    monkeypatch.setattr(  # type: ignore[attr-defined]
        imports_api,
        "settings",
        Settings(data_dir=tmp_path, default_csv=partial_csv.name),
    )

    response = client.post("/api/imports/seed")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "partial"
    assert body["row_count"] == 2
    assert body["valid_row_count"] == 1
    assert body["invalid_row_count"] == 1
    assert body["listing_count"] == 1
    assert body["validation_errors"]
