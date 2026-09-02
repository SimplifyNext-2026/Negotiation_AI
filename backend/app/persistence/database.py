import json
import sqlite3
from collections.abc import Iterator, MutableMapping
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from threading import RLock
from typing import Any, Callable, Generic, TypeVar

from pydantic import BaseModel

from backend.app.config import settings
from backend.app.domain.consent import ConsentRecord
from backend.app.domain.contact import Contact
from backend.app.domain.conversation import ConversationMessage
from backend.app.domain.imports import CompanyListingImport
from backend.app.domain.listing import Listing
from backend.app.domain.living_condition import LivingConditionFact
from backend.app.domain.outreach import OutreachSession
from backend.app.domain.search_policy import UserSearchPolicy

T = TypeVar("T")


def _json(value: Any) -> str:
    if isinstance(value, BaseModel):
        value = value.model_dump(mode="json")
    elif isinstance(value, list):
        value = [item.model_dump(mode="json") if isinstance(item, BaseModel) else item for item in value]
    return json.dumps(value, sort_keys=True, separators=(",", ":"))


class SQLiteMapping(MutableMapping[str, T], Generic[T]):
    """A dict-compatible facade over a two-column SQLite JSON table."""

    def __init__(self, store: "SQLiteStore", table: str, decode: Callable[[Any], T]) -> None:
        self.store, self.table, self.decode = store, table, decode

    def __getitem__(self, key: str) -> T:
        with self.store.connect() as connection:
            row = connection.execute(f"SELECT payload FROM {self.table} WHERE key = ?", (key,)).fetchone()
        if row is None:
            raise KeyError(key)
        return self.decode(json.loads(row[0]))

    def __setitem__(self, key: str, value: T) -> None:
        with self.store.connect() as connection:
            connection.execute(
                f"INSERT INTO {self.table} (key, payload) VALUES (?, ?) "
                "ON CONFLICT(key) DO UPDATE SET payload = excluded.payload",
                (key, _json(value)),
            )

    def __delitem__(self, key: str) -> None:
        with self.store.connect() as connection:
            cursor = connection.execute(f"DELETE FROM {self.table} WHERE key = ?", (key,))
            if cursor.rowcount == 0:
                raise KeyError(key)

    def __iter__(self) -> Iterator[str]:
        with self.store.connect() as connection:
            rows = connection.execute(f"SELECT key FROM {self.table} ORDER BY key").fetchall()
        return iter(row[0] for row in rows)

    def __len__(self) -> int:
        with self.store.connect() as connection:
            return int(connection.execute(f"SELECT COUNT(*) FROM {self.table}").fetchone()[0])

    def replace(self, values: dict[str, T]) -> None:
        with self.store.connect() as connection:
            connection.execute(f"DELETE FROM {self.table}")
            connection.executemany(
                f"INSERT INTO {self.table} (key, payload) VALUES (?, ?)",
                [(key, _json(value)) for key, value in values.items()],
            )


class SQLiteStore:
    TABLES = (
        "imports", "listings", "contacts", "consents", "facts", "outreach",
        "messages", "raw_rows", "validation_errors", "search_policies",
        "webhook_receipts",
    )

    def __init__(self, database_path: str | Path | None = None) -> None:
        self.database_path = Path(database_path or settings.database_path).resolve()
        self.state_lock = RLock()
        self.database_path.parent.mkdir(parents=True, exist_ok=True)
        self.initialize()
        self._bind_mappings()

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        with self.state_lock:
            connection = sqlite3.connect(self.database_path, timeout=30)
            connection.execute("PRAGMA foreign_keys = ON")
            connection.execute("PRAGMA busy_timeout = 30000")
            try:
                yield connection
                connection.commit()
            except Exception:
                connection.rollback()
                raise
            finally:
                connection.close()

    def initialize(self) -> None:
        with self.connect() as connection:
            connection.execute("PRAGMA journal_mode = WAL")
            for table in self.TABLES:
                connection.execute(f"CREATE TABLE IF NOT EXISTS {table} (key TEXT PRIMARY KEY NOT NULL, payload TEXT NOT NULL)")

    def _bind_mappings(self) -> None:
        self._listings = SQLiteMapping(self, "listings", Listing.model_validate)
        self._contacts = SQLiteMapping(self, "contacts", Contact.model_validate)
        self._consents = SQLiteMapping(self, "consents", ConsentRecord.model_validate)
        self._facts = SQLiteMapping(self, "facts", lambda data: [LivingConditionFact.model_validate(item) for item in data])
        self._outreach = SQLiteMapping(self, "outreach", OutreachSession.model_validate)
        self._messages = SQLiteMapping(self, "messages", lambda data: [ConversationMessage.model_validate(item) for item in data])
        self._raw_rows = SQLiteMapping(self, "raw_rows", dict)
        self._search_policies = SQLiteMapping(self, "search_policies", UserSearchPolicy.model_validate)

    def reconfigure(self, database_path: str | Path) -> None:
        """Point this facade at an isolated database, primarily for tests."""
        self.database_path = Path(database_path).resolve()
        self.database_path.parent.mkdir(parents=True, exist_ok=True)
        self.initialize()
        self._bind_mappings()

    @property
    def import_record(self) -> CompanyListingImport | None:
        with self.connect() as connection:
            row = connection.execute("SELECT payload FROM imports ORDER BY key LIMIT 1").fetchone()
        return CompanyListingImport.model_validate_json(row[0]) if row else None

    @import_record.setter
    def import_record(self, value: CompanyListingImport | None) -> None:
        with self.connect() as connection:
            connection.execute("DELETE FROM imports")
            if value is not None:
                connection.execute("INSERT INTO imports (key, payload) VALUES (?, ?)", (value.import_id, _json(value)))

    @property
    def listings(self): return self._listings
    @listings.setter
    def listings(self, value): self._listings.replace(value)
    @property
    def contacts(self): return self._contacts
    @contacts.setter
    def contacts(self, value): self._contacts.replace(value)
    @property
    def consents(self): return self._consents
    @consents.setter
    def consents(self, value): self._consents.replace(value)
    @property
    def facts(self): return self._facts
    @facts.setter
    def facts(self, value): self._facts.replace(value)
    @property
    def outreach(self): return self._outreach
    @outreach.setter
    def outreach(self, value): self._outreach.replace(value)
    @property
    def messages(self): return self._messages
    @messages.setter
    def messages(self, value): self._messages.replace(value)
    @property
    def raw_rows(self): return self._raw_rows
    @raw_rows.setter
    def raw_rows(self, value): self._raw_rows.replace(value)
    @property
    def search_policies(self): return self._search_policies
    @search_policies.setter
    def search_policies(self, value): self._search_policies.replace(value)

    @property
    def validation_errors(self) -> list[Any]:
        with self.connect() as connection:
            rows = connection.execute("SELECT payload FROM validation_errors ORDER BY key").fetchall()
        return [json.loads(row[0]) for row in rows]

    @validation_errors.setter
    def validation_errors(self, values: list[Any]) -> None:
        with self.connect() as connection:
            connection.execute("DELETE FROM validation_errors")
            connection.executemany(
                "INSERT INTO validation_errors (key, payload) VALUES (?, ?)",
                [(f"{index:09d}", _json(value)) for index, value in enumerate(values)],
            )

    def reset(self) -> None:
        """Clear rows only; never remove the configured database file."""
        with self.connect() as connection:
            for table in self.TABLES:
                connection.execute(f"DELETE FROM {table}")

    def claim_webhook_message(self, message_id: str) -> bool:
        """Atomically reserve an inbound provider ID for exactly-once processing."""
        key = f"inbound:{message_id}"
        payload = {
            "message_id": message_id,
            "status": "PROCESSING",
            "updated_at": datetime.now(timezone.utc).isoformat(),
        }
        with self.connect() as connection:
            cursor = connection.execute(
                "INSERT OR IGNORE INTO webhook_receipts (key, payload) VALUES (?, ?)",
                (key, _json(payload)),
            )
        return cursor.rowcount == 1

    def complete_webhook_message(self, message_id: str, status: str) -> None:
        key = f"inbound:{message_id}"
        payload = {
            "message_id": message_id,
            "status": status,
            "updated_at": datetime.now(timezone.utc).isoformat(),
        }
        with self.connect() as connection:
            connection.execute(
                "UPDATE webhook_receipts SET payload = ? WHERE key = ?",
                (_json(payload), key),
            )

    def release_webhook_message(self, message_id: str) -> None:
        with self.connect() as connection:
            connection.execute(
                "DELETE FROM webhook_receipts WHERE key = ?",
                (f"inbound:{message_id}",),
            )

    def claim_webhook_delivery(
        self, message_id: str, status: str, occurred_at: str | None
    ) -> bool:
        """Atomically reserve one exact provider delivery-status callback."""
        key = self._delivery_receipt_key(message_id, status, occurred_at)
        payload = {
            "message_id": message_id,
            "status": "PROCESSING",
            "delivery_status": status,
            "occurred_at": occurred_at,
            "updated_at": datetime.now(timezone.utc).isoformat(),
        }
        with self.connect() as connection:
            cursor = connection.execute(
                "INSERT OR IGNORE INTO webhook_receipts (key, payload) VALUES (?, ?)",
                (key, _json(payload)),
            )
        return cursor.rowcount == 1

    def complete_webhook_delivery(
        self,
        message_id: str,
        status: str,
        occurred_at: str | None,
        outcome: str,
    ) -> None:
        key = self._delivery_receipt_key(message_id, status, occurred_at)
        payload = {
            "message_id": message_id,
            "status": outcome,
            "delivery_status": status,
            "occurred_at": occurred_at,
            "updated_at": datetime.now(timezone.utc).isoformat(),
        }
        with self.connect() as connection:
            connection.execute(
                "UPDATE webhook_receipts SET payload = ? WHERE key = ?",
                (_json(payload), key),
            )

    def release_webhook_delivery(
        self, message_id: str, status: str, occurred_at: str | None
    ) -> None:
        with self.connect() as connection:
            connection.execute(
                "DELETE FROM webhook_receipts WHERE key = ?",
                (self._delivery_receipt_key(message_id, status, occurred_at),),
            )

    @staticmethod
    def _delivery_receipt_key(
        message_id: str, status: str, occurred_at: str | None
    ) -> str:
        return f"delivery:{message_id}:{status}:{occurred_at or ''}"


# EventBus intentionally remains process-local; only domain state is persisted.
store = SQLiteStore()
InMemoryStore = SQLiteStore
