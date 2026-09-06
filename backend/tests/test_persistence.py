import sqlite3
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import backend.app.config as config_module
from backend.app.config import Settings
from backend.app.domain.listing import ListingState
from backend.app.domain.search_policy import UserSearchPolicy
from backend.app.main import app
from backend.app.persistence.database import SQLiteStore, store


client = TestClient(app)


@pytest.fixture(autouse=True)
def clean_store():
    store.reset()
    yield
    store.reset()


def test_schema_initializes_automatically(tmp_path: Path) -> None:
    database_path = tmp_path / "nested" / "persistence.sqlite3"
    SQLiteStore(database_path)

    assert database_path.exists()
    with sqlite3.connect(database_path) as connection:
        tables = {
            row[0]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'"
            )
        }
    assert set(SQLiteStore.TABLES) <= tables


def test_database_path_loads_from_project_env(monkeypatch) -> None:
    monkeypatch.delenv("DATABASE_PATH", raising=False)
    monkeypatch.setattr(
        config_module,
        "dotenv_values",
        lambda _path: {"DATABASE_PATH": "data/local/test-validation.sqlite3"},
    )

    loaded = Settings.from_env()

    assert loaded.database_path == (
        loaded.project_root / "data" / "local" / "test-validation.sqlite3"
    ).resolve()


def test_all_mvp_state_survives_store_reinstantiation(
    isolated_database: Path,
) -> None:
    assert client.post("/api/imports/seed").status_code == 200
    assert client.post(
        "/api/chat",
        json={"session_id": "SESSION_RESTART", "message": "Clementi under S$1,400"},
    ).status_code == 200
    assert client.post(
        "/api/outreach/start",
        json={
            "session_id": "SESSION_RESTART",
            "listing_ids": ["CSV_002"],
            "channel": "SIMULATOR",
        },
    ).status_code == 200
    assert client.post(
        "/api/outreach/demo-reply",
        json={
            "listing_id": "CSV_002",
            "message_id": "MSG_RESTART",
            "text": "Visitors depend on approval.",
        },
    ).status_code == 200
    assert client.post("/api/listings/CSV_002/follow-ups", json={}).status_code == 200
    store.validation_errors = [{"row_number": 99, "field": "rent", "code": "demo", "message": "demo"}]

    restarted = SQLiteStore(isolated_database)

    assert restarted.import_record is not None
    assert restarted.import_record.status == "IMPORTED"
    assert restarted.listings["CSV_002"].listing_id == "CSV_002"
    contact = restarted.contacts["CSV_002"]
    assert restarted.consents[contact.contact_id].status.value == "AUTHORIZED"
    assert restarted.raw_rows["CSV_002"]["listing_id"] == "CSV_002"
    assert restarted.outreach["CSV_002"].follow_up_required is True
    messages = restarted.messages["CSV_002"]
    assert [message.message_type for message in messages] == [
        "INITIAL_OUTREACH",
        "REPLY",
        "FOLLOW_UP",
    ]
    inbound = messages[1]
    assert inbound.message_id == "MSG_RESTART"
    assert inbound.direction.value == "inbound"
    assert inbound.created_at is not None
    facts = restarted.facts["CSV_002"]
    assert facts
    assert all(fact.source_message_id == "MSG_RESTART" for fact in facts)
    assert any(fact.needs_follow_up for fact in facts)
    assert restarted.search_policies["SESSION_RESTART"].rent.max_monthly == 1400
    assert restarted.validation_errors[0]["row_number"] == 99


def test_rental_requirement_fields_round_trip(isolated_database: Path) -> None:
    response = client.post(
        "/api/chat",
        json={
            "session_id": "SESSION_FIELDS",
            "message": "Common room near Clementi MRT under S$1,500, moving in October, 6 month lease",
        },
    )
    assert response.status_code == 200
    restarted = SQLiteStore(isolated_database)
    policy = restarted.search_policies["SESSION_FIELDS"]
    assert policy.room_type == "COMMON_ROOM"
    assert policy.area.mrt_names == ["Clementi MRT"]
    assert policy.move_in_date == "October"
    assert policy.lease_duration_months == 6


def test_deposit_basis_and_calculated_amount_round_trip(isolated_database: Path) -> None:
    assert client.post("/api/imports/seed").status_code == 200
    response = client.post("/api/outreach/demo-reply", json={
        "listing_id": "CSV_001", "message_id": "MSG_DEPOSIT_ROUND_TRIP",
        "text": "Deposit is two months.",
    })
    assert response.status_code == 200

    restarted = SQLiteStore(isolated_database)
    deposit = next(fact for fact in restarted.facts["CSV_001"] if fact.field.value == "DEPOSIT_AMOUNT")
    assert deposit.deposit_basis_months == 2
    assert deposit.calculated_amount == 2500
    assert deposit.value == 2500
    assert deposit.amount_is_calculated is True


def test_reset_clears_database_and_seed_can_run_again() -> None:
    assert client.post("/api/imports/seed").status_code == 200
    assert len(store.listings) == 50

    store.reset()

    assert store.import_record is None
    for table in SQLiteStore.TABLES:
        with store.connect() as connection:
            assert connection.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0] == 0
    assert client.post("/api/imports/seed").status_code == 200
    assert len(store.listings) == 50


def test_seed_does_not_rewrite_state_that_a_restart_restored() -> None:
    """The frontend seeds on every load, including the reload that recovers a session."""
    assert client.post("/api/imports/seed").status_code == 200
    store.listings["CSV_001"] = store.listings["CSV_001"].model_copy(
        update={"state": ListingState.OUTREACH_READY}
    )
    store.search_policies["SESSION_SEEDED"] = UserSearchPolicy.model_validate(
        {"rent": {"max_monthly": 1400}}
    )

    second = client.post("/api/imports/seed")

    assert second.status_code == 200
    assert second.json()["listing_count"] == 50
    assert second.json()["consents_attached"] is True
    assert store.listings["CSV_001"].state == ListingState.OUTREACH_READY
    assert store.search_policies["SESSION_SEEDED"].rent.max_monthly == 1400


def test_demo_reset_still_reseeds_from_the_csv() -> None:
    """Idempotent seeding must not disable the deliberate reset path."""
    assert client.post("/api/imports/seed").status_code == 200
    store.listings["CSV_001"] = store.listings["CSV_001"].model_copy(
        update={"state": ListingState.OUTREACH_READY}
    )
    store.search_policies["SESSION_SEEDED"] = UserSearchPolicy()

    assert client.post("/api/imports/demo-reset", json={}).status_code == 200

    assert store.listings["CSV_001"].state == ListingState.VALIDATED
    assert "SESSION_SEEDED" not in store.search_policies
