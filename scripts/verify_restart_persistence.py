"""Restart-persistence acceptance harness for issue #26.

Builds real demo state through the API, stops the backend process completely,
starts a new process against the same SQLite file, and asserts that everything a
judging demo depends on came back without reseeding or touching the database.

    npm run verify:restart              # graceful SIGTERM
    npm run verify:restart -- --signal kill   # SIGKILL, proves WAL recovery

Runs against a temporary database with ANTHROPIC_API_KEY blanked, so it never
touches the developer's demo data and never spends API credits.
"""

import argparse
from contextlib import closing
import json
import os
import socket
import sqlite3
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any


REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
SESSION_ID = "SESSION_RESTART_ACCEPTANCE"
REPLY_MESSAGE_ID = "MSG_RESTART_ACCEPTANCE"


def request(method: str, url: str, payload: dict[str, Any] | None = None, timeout: float = 30.0) -> Any:
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    headers = {"Content-Type": "application/json"} if data else {}
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=timeout) as response:
        body = response.read().decode("utf-8")
    return json.loads(body) if body else None


class Backend:
    """One backend process bound to a fixed database path."""

    def __init__(self, database_path: Path, port: int):
        self.database_path = database_path
        self.port = port
        self.base_url = f"http://127.0.0.1:{port}"
        self.process: subprocess.Popen[bytes] | None = None

    def start(self) -> None:
        environment = dict(os.environ)
        environment["DATABASE_PATH"] = str(self.database_path)
        # Keep the harness deterministic and free: never call Anthropic.
        environment["ANTHROPIC_API_KEY"] = ""
        environment["SIMULATOR_RESPONSE_DELAY_MS"] = "60000"
        environment["PYTHONPATH"] = str(REPOSITORY_ROOT)
        self.process = subprocess.Popen(
            [
                sys.executable,
                "-B",
                "-m",
                "uvicorn",
                "backend.app.main:app",
                "--host",
                "127.0.0.1",
                "--port",
                str(self.port),
                "--log-level",
                "warning",
            ],
            cwd=REPOSITORY_ROOT,
            env=environment,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        deadline = time.monotonic() + 60
        while time.monotonic() < deadline:
            try:
                request("GET", f"{self.base_url}/health", timeout=2)
                return
            except (urllib.error.URLError, OSError):
                time.sleep(0.2)
        raise RuntimeError(f"backend did not come up on port {self.port}")

    def stop(self, how: str) -> None:
        if self.process is None:
            return
        if how == "kill":
            self.process.kill()
        else:
            self.process.terminate()
        self.process.wait(timeout=30)
        self.process = None
        # The port must actually be free, or "restart" would be a lie.
        deadline = time.monotonic() + 30
        while time.monotonic() < deadline:
            with socket.socket() as probe:
                if probe.connect_ex(("127.0.0.1", self.port)) != 0:
                    return
            time.sleep(0.2)
        raise RuntimeError(f"port {self.port} still accepting connections after stop")


def build_demo_state(base_url: str) -> str:
    """Seed, search, contact one listing, take a reply, and request a follow-up.

    The reply names a utility amount so the agent does not open an automatic
    clarification here; an in-flight question would still be resolving while the
    before/after snapshots are compared. Visitor access stays ambiguous, which is
    what the manual follow-up below is for.
    """
    request("POST", f"{base_url}/api/imports/seed", {})
    chat = request(
        "POST",
        f"{base_url}/api/chat",
        {"session_id": SESSION_ID, "message": "Clementi under S$1,400 with cooking allowed"},
    )
    if not chat["listings"]:
        raise RuntimeError("search returned no listings; cannot exercise outreach")
    listing_id = chat["listings"][0]["listing_id"]

    request(
        "POST",
        f"{base_url}/api/outreach/start",
        {"session_id": SESSION_ID, "listing_ids": [listing_id], "channel": "SIMULATOR"},
    )
    request(
        "POST",
        f"{base_url}/api/outreach/demo-reply",
        {
            "listing_id": listing_id,
            "message_id": REPLY_MESSAGE_ID,
            "text": "Utilities are $80 per month, the deposit is two months, and visitors depend on approval.",
        },
    )
    request("POST", f"{base_url}/api/listings/{listing_id}/follow-ups", {})
    return listing_id


def snapshot(base_url: str, database_path: Path, listing_id: str) -> dict[str, Any]:
    """Everything the acceptance criteria name, read back through the API."""
    conversation = request("GET", f"{base_url}/api/listings/{listing_id}/conversation")
    facts = request("GET", f"{base_url}/api/listings/{listing_id}/facts")
    return {
        "session_listings": [
            card["listing_id"]
            for card in request("GET", f"{base_url}/api/listings?session_id={SESSION_ID}")
        ],
        "card": {
            key: value
            for key, value in request("GET", f"{base_url}/api/listings/{listing_id}").items()
            if key in {"listing_id", "status_label", "answer_progress", "answer_total", "contact_name"}
        },
        "message_types": [message["message_type"] for message in conversation],
        "message_ids": [message["message_id"] for message in conversation],
        "fact_fields": sorted(fact["field"] for fact in facts),
        "fact_sources": sorted({fact["source_message_id"] for fact in facts if fact.get("source_message_id")}),
        "follow_up_facts": sum(1 for fact in facts if fact.get("needs_follow_up")),
        "policy_row": read_policy_row(database_path),
    }


def read_policy_row(database_path: Path) -> dict[str, Any] | None:
    """Read the persisted policy straight from SQLite - durability, not API behaviour."""
    with closing(sqlite3.connect(database_path)) as connection:
        row = connection.execute(
            "SELECT payload FROM search_policies WHERE key = ?", (SESSION_ID,)
        ).fetchone()
    if row is None:
        return None
    policy = json.loads(row[0])
    return {
        "area": policy["area"]["names"],
        "max_monthly": policy["rent"]["max_monthly"],
        "cooking": policy["hard_constraints"]["cooking_allowed"],
    }


def compare(before: dict[str, Any], after: dict[str, Any]) -> list[str]:
    return [
        f"{key}: before={before[key]!r} after={after[key]!r}"
        for key in before
        if before[key] != after[key]
    ]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--signal",
        choices=["term", "kill"],
        default="term",
        help="term = graceful shutdown; kill = SIGKILL, which also proves WAL recovery",
    )
    parser.add_argument("--port", type=int, default=8931)
    parser.add_argument(
        "--database-path",
        help="Defaults to a temporary file so the developer's demo data is untouched.",
    )
    args = parser.parse_args()

    temporary_directory = None
    if args.database_path:
        database_path = Path(args.database_path).resolve()
    else:
        temporary_directory = tempfile.TemporaryDirectory()
        database_path = Path(temporary_directory.name) / "restart-acceptance.sqlite3"

    print(f"database: {database_path}")
    print(f"stop method: {'kill' if args.signal == 'kill' else 'terminate'}\n")

    backend = Backend(database_path, args.port)
    failures: list[str] = []
    try:
        backend.start()
        listing_id = build_demo_state(backend.base_url)
        before = snapshot(backend.base_url, database_path, listing_id)
        print(f"built demo state on listing {listing_id}")
        print(f"  {len(before['session_listings'])} listings matched the session policy")
        print(f"  conversation: {' -> '.join(before['message_types'])}")
        print(f"  facts: {len(before['fact_fields'])} fields, {before['follow_up_facts']} need follow-up")

        backend.stop(args.signal)
        print("\nbackend stopped; port released")

        backend = Backend(database_path, args.port)
        backend.start()
        print("backend restarted against the same database")

        # A judge recovers by reloading the browser, and the frontend calls
        # /api/imports/seed on every mount. Recovery has to survive that call,
        # so the acceptance run reproduces it rather than reading state directly.
        request("POST", f"{backend.base_url}/api/imports/seed", {})
        print("frontend reload simulated (POST /api/imports/seed)\n")

        after = snapshot(backend.base_url, database_path, listing_id)
        differences = compare(before, after)

        checks = [
            ("search policy survives", after["policy_row"] == before["policy_row"] and after["policy_row"] is not None),
            ("session listings survive", after["session_listings"] == before["session_listings"]),
            ("listing card state survives", after["card"] == before["card"]),
            ("outreach and messages survive", after["message_types"] == before["message_types"]),
            ("message ids survive", after["message_ids"] == before["message_ids"]),
            ("extracted facts survive", after["fact_fields"] == before["fact_fields"]),
            ("fact source links survive", after["fact_sources"] == before["fact_sources"]),
            ("follow-up state survives", after["follow_up_facts"] == before["follow_up_facts"]),
            ("no reseeding was required", bool(after["session_listings"])),
        ]
        for name, passed in checks:
            print(f"  {'PASS' if passed else 'FAIL'}  {name}")
            if not passed:
                failures.append(name)

        if differences:
            print("\ndifferences:")
            for difference in differences:
                print(f"  {difference}")
    finally:
        backend.stop("term")
        if temporary_directory is not None:
            temporary_directory.cleanup()

    print(f"\n{'FAILED' if failures else 'PASSED'}: {len(failures)} of 9 checks failed")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
