"""Verify the public AWS judging flow without exposing credentials."""

import argparse
import json
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any


def request(base_url: str, path: str, payload: dict[str, Any] | None = None) -> Any:
    data = None if payload is None else json.dumps(payload).encode("utf-8")
    headers = {} if data is None else {"Content-Type": "application/json"}
    method = "GET" if data is None else "POST"
    api_request = urllib.request.Request(
        f"{base_url.rstrip('/')}{path}",
        data=data,
        headers=headers,
        method=method,
    )
    with urllib.request.urlopen(api_request, timeout=90) as response:
        return json.loads(response.read().decode("utf-8"))


def verify_persisted_session(base_url: str, session_id: str) -> None:
    policy_response = request(
        base_url,
        f"/api/chat/sessions/{urllib.parse.quote(session_id)}",
    )
    snapshot = request(
        base_url,
        f"/api/negotiations/sessions/{urllib.parse.quote(session_id)}",
    )
    if policy_response.get("policy", {}).get("rent", {}).get("max_monthly") != 1500:
        raise RuntimeError("The saved search policy did not survive the backend restart.")
    if not snapshot.get("conversations"):
        raise RuntimeError("The negotiation snapshot did not survive the backend restart.")
    print("PASS persisted search and negotiation state are available after restart")


def verify_flow(base_url: str, session_id: str, expect_claude: bool = True) -> None:
    if request(base_url, "/health") != {"status": "ok"}:
        raise RuntimeError("The public health endpoint is not healthy.")
    readiness = request(base_url, "/ready")
    if readiness.get("database") != "reachable":
        raise RuntimeError("The persistent database is not ready.")
    print("PASS public health and persistent database readiness")

    request(base_url, "/api/simulator/reset", {})
    chat = request(
        base_url,
        "/api/chat",
        {
            "session_id": session_id,
            "message": "Find a common room near Clementi under S$1,500 with cooking allowed",
        },
    )
    if expect_claude and not any("by Claude" in activity for activity in chat.get("activity", [])):
        raise RuntimeError("Hosted requirement parsing used the fallback instead of Claude.")
    listings = chat.get("listings", [])
    if not listings:
        raise RuntimeError("The hosted search returned no canonical demo listings.")
    parser_name = "Claude" if expect_claude else "configured parser"
    print(f"PASS {parser_name} parsed the hosted search and returned listings")

    listing_ids = [listing["listing_id"] for listing in listings[:5]]
    request(
        base_url,
        "/api/negotiations/shortlist",
        {"session_id": session_id, "listing_ids": listing_ids},
    )
    deadline = time.monotonic() + 120
    while time.monotonic() < deadline:
        snapshot = request(
            base_url,
            f"/api/negotiations/sessions/{urllib.parse.quote(session_id)}",
        )
        for conversation in snapshot.get("conversations", []):
            if conversation.get("status") == "USER_ESCALATION":
                request(
                    base_url,
                    f"/api/negotiations/conversations/{conversation['conversation_id']}/approval",
                    {"decision": "reject"},
                )
        if (snapshot.get("comparison") or {}).get("complete"):
            print("PASS canonical hosted negotiation reached a comparable outcome")
            return
        time.sleep(2)
    raise RuntimeError("The canonical hosted negotiation did not complete in time.")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", required=True)
    parser.add_argument("--session-id", required=True)
    parser.add_argument("--persistence-only", action="store_true")
    parser.add_argument(
        "--allow-fallback",
        action="store_true",
        help="Allow the deterministic parser for local container validation only.",
    )
    args = parser.parse_args()

    try:
        if args.persistence_only:
            verify_persisted_session(args.base_url, args.session_id)
        else:
            verify_flow(args.base_url, args.session_id, expect_claude=not args.allow_fallback)
    except (RuntimeError, urllib.error.URLError, TimeoutError) as error:
        print(f"FAIL {error}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
