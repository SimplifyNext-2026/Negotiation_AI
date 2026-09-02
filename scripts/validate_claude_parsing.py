"""Manual acceptance driver for Claude-backed requirement parsing (issue #25).

This script spends real Anthropic credits, so it refuses to run without --live.
Point it at an already-running backend that was started with ANTHROPIC_API_KEY set.

    npm run dev:backend
    npm run validate:claude -- --live

Scenarios are grouped into conversations. Turns inside one conversation share a
session id, which is what exercises the session-state merge.
"""

import argparse
import json
import sys
import urllib.error
import urllib.request
from typing import Any, Callable


Policy = dict[str, Any]
Check = tuple[str, Callable[[dict[str, Any]], bool]]


def area(body: dict[str, Any]) -> list[str]:
    return body["policy"]["area"]["names"]


def rent(body: dict[str, Any], bound: str) -> int | None:
    return body["policy"]["rent"][bound]


def hard(body: dict[str, Any], field: str) -> Any:
    return body["policy"]["hard_constraints"][field]


def claude_ran(body: dict[str, Any]) -> bool:
    return any("by Claude" in entry for entry in body["activity"])


def is_empty_policy(body: dict[str, Any]) -> bool:
    """No requirement may be invented from small talk."""
    policy = body["policy"]
    return (
        not policy["area"]["names"]
        and not policy["area"]["mrt_names"]
        and policy["area"]["max_mrt_minutes"] is None
        and policy["rent"]["min_monthly"] is None
        and policy["rent"]["max_monthly"] is None
        and policy["room_type"] is None
        and policy["move_in_date"] is None
        and policy["lease_duration_months"] is None
        and all(value is None for value in policy["hard_constraints"].values())
        and policy["preferences"]["visitors_allowed"] is None
    )


# Each conversation: (id, description, [(turn label, message, [checks])])
CONVERSATIONS: list[tuple[str, str, list[tuple[str, str, list[Check]]]]] = [
    (
        "E1",
        "English full requirement in one turn",
        [
            (
                "E1",
                "I need a common room near Clementi under S$1,500 with cooking allowed",
                [
                    ("Claude parsed the turn", claude_ran),
                    ("area includes Clementi", lambda b: "Clementi" in area(b)),
                    ("max_monthly == 1500", lambda b: rent(b, "max_monthly") == 1500),
                    ("room_type == COMMON_ROOM", lambda b: b["policy"]["room_type"] == "COMMON_ROOM"),
                    ("cooking_allowed is True", lambda b: hard(b, "cooking_allowed") is True),
                    ("listings returned", lambda b: len(b["listings"]) > 0),
                ],
            )
        ],
    ),
    (
        "E2",
        "English explicit min and max rent direction",
        [
            (
                "E2",
                "Looking for a room near Clementi above S$1,000 and under S$1,400",
                [
                    ("Claude parsed the turn", claude_ran),
                    ("min_monthly == 1000", lambda b: rent(b, "min_monthly") == 1000),
                    ("max_monthly == 1400", lambda b: rent(b, "max_monthly") == 1400),
                ],
            )
        ],
    ),
    (
        "E3",
        "English missing budget, then follow-ups that must preserve state",
        [
            (
                "E3a",
                "I want a room near Clementi and cooking must be allowed",
                [
                    ("Claude parsed the turn", claude_ran),
                    ("needs_max_budget is True", lambda b: b["policy"]["needs_max_budget"] is True),
                    ("no listings while budget unknown", lambda b: b["listings"] == []),
                    ("reply asks for upper budget", lambda b: "budget" in b["reply"].lower()),
                ],
            ),
            (
                "E3b",
                "1500",
                [
                    ("max_monthly == 1500", lambda b: rent(b, "max_monthly") == 1500),
                    ("area survived the follow-up", lambda b: "Clementi" in area(b)),
                    ("cooking survived the follow-up", lambda b: hard(b, "cooking_allowed") is True),
                    ("listings returned", lambda b: len(b["listings"]) > 0),
                ],
            ),
            (
                "E3c",
                "It also has to be furnished",
                [
                    ("furnished is True", lambda b: hard(b, "furnished") is True),
                    ("max_monthly still 1500", lambda b: rent(b, "max_monthly") == 1500),
                    ("area still Clementi", lambda b: "Clementi" in area(b)),
                    ("cooking still True", lambda b: hard(b, "cooking_allowed") is True),
                ],
            ),
        ],
    ),
    (
        "E4",
        "English area the deterministic parser cannot know",
        [
            (
                "E4",
                "Find me a studio in Tampines under S$1,800",
                [
                    ("Claude parsed the turn", claude_ran),
                    ("area includes Tampines", lambda b: "Tampines" in area(b)),
                    ("room_type == STUDIO", lambda b: b["policy"]["room_type"] == "STUDIO"),
                ],
            )
        ],
    ),
    (
        "E5",
        "Bare greeting takes the greeting branch",
        [
            (
                "E5",
                "Hi",
                [
                    ("greeting activity", lambda b: b["activity"][0] == "Greeting received"),
                    ("no listings", lambda b: b["listings"] == []),
                    ("no requirements invented", is_empty_policy),
                ],
            )
        ],
    ),
    (
        "E6",
        "Conversational small talk must not invent requirements",
        [
            (
                "E6",
                "Hi there, how are you doing today?",
                [
                    ("Claude parsed the turn", claude_ran),
                    ("no requirements invented", is_empty_policy),
                ],
            )
        ],
    ),
    (
        "E7",
        "Contradictory rent range triggers clarification",
        [
            (
                "E7",
                "I want something above S$3,000 but under S$1,500",
                [
                    ("warnings populated", lambda b: len(b["policy"]["warnings"]) > 0),
                    ("no listings", lambda b: b["listings"] == []),
                    ("reply asks about the range", lambda b: "contradictory" in b["reply"].lower()),
                ],
            )
        ],
    ),
    (
        "K1",
        "Korean full requirement in one turn",
        [
            (
                "K1",
                "클레멘티 근처에 월세 1500달러 이하 공용방 찾아줘. 요리 가능해야 해.",
                [
                    ("Claude parsed the turn", claude_ran),
                    ("area includes Clementi", lambda b: "Clementi" in area(b)),
                    ("max_monthly == 1500", lambda b: rent(b, "max_monthly") == 1500),
                    ("room_type == COMMON_ROOM", lambda b: b["policy"]["room_type"] == "COMMON_ROOM"),
                    ("cooking_allowed is True", lambda b: hard(b, "cooking_allowed") is True),
                    ("listings returned", lambda b: len(b["listings"]) > 0),
                ],
            )
        ],
    ),
    (
        "K2",
        "Korean min and max rent direction",
        [
            (
                "K2",
                "월세 1000달러 이상 1400달러 이하인 방을 찾아줘",
                [
                    ("Claude parsed the turn", claude_ran),
                    ("min_monthly == 1000", lambda b: rent(b, "min_monthly") == 1000),
                    ("max_monthly == 1400", lambda b: rent(b, "max_monthly") == 1400),
                ],
            )
        ],
    ),
    (
        "K3",
        "Korean missing budget, then a follow-up that must preserve state",
        [
            (
                "K3a",
                "클레멘티 근처에 요리 가능한 방 찾아줘",
                [
                    ("Claude parsed the turn", claude_ran),
                    ("needs_max_budget is True", lambda b: b["policy"]["needs_max_budget"] is True),
                    ("no listings while budget unknown", lambda b: b["listings"] == []),
                ],
            ),
            (
                "K3b",
                "1500",
                [
                    ("max_monthly == 1500", lambda b: rent(b, "max_monthly") == 1500),
                    ("area survived the follow-up", lambda b: "Clementi" in area(b)),
                    ("cooking survived the follow-up", lambda b: hard(b, "cooking_allowed") is True),
                ],
            ),
        ],
    ),
    (
        "K4",
        "Korean small talk must not invent requirements",
        [
            (
                "K4",
                "안녕하세요, 오늘 날씨가 정말 좋네요.",
                [("no requirements invented", is_empty_policy)],
            )
        ],
    ),
]


def post(base_url: str, path: str, payload: dict[str, Any], timeout: float) -> dict[str, Any]:
    request = urllib.request.Request(
        f"{base_url}{path}",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8"))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--live",
        action="store_true",
        help="Required. Confirms you accept real Anthropic API charges.",
    )
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    parser.add_argument("--timeout", type=float, default=90.0)
    parser.add_argument("--transcript", help="Write full request/response JSON here")
    parser.add_argument(
        "--expect-fallback",
        action="store_true",
        help="Assert the deterministic fallback answered instead of Claude "
        "(run the backend without ANTHROPIC_API_KEY).",
    )
    args = parser.parse_args()

    if not args.live:
        print("Refusing to run without --live: this script spends real API credits.")
        return 2

    try:
        post(args.base_url, "/api/imports/demo-reset", {}, args.timeout)
    except (urllib.error.URLError, OSError) as exc:
        print(f"Cannot reach the backend at {args.base_url}: {exc}")
        print("Start it first with: npm run dev:backend")
        return 2

    transcript: list[dict[str, Any]] = []
    failures: list[str] = []
    total_checks = 0

    for conversation_id, description, turns in CONVERSATIONS:
        session_id = f"VALIDATE_{conversation_id}"
        print(f"\n{conversation_id}  {description}")
        for label, message, checks in turns:
            body = post(
                args.base_url,
                "/api/chat",
                {"session_id": session_id, "message": message},
                args.timeout,
            )
            transcript.append(
                {
                    "conversation": conversation_id,
                    "turn": label,
                    "session_id": session_id,
                    "message": message,
                    "response": body,
                }
            )
            print(f"  [{label}] {message}")
            for check_name, check in checks:
                if args.expect_fallback and check_name == "Claude parsed the turn":
                    check_name = "fallback answered (no Claude)"
                    result = not claude_ran(body)
                else:
                    result = bool(check(body))
                total_checks += 1
                print(f"      {'PASS' if result else 'FAIL'}  {check_name}")
                if not result:
                    failures.append(f"{label}: {check_name}")

    if args.transcript:
        with open(args.transcript, "w", encoding="utf-8") as handle:
            json.dump(transcript, handle, ensure_ascii=False, indent=2)
        print(f"\nTranscript written to {args.transcript}")

    passed = total_checks - len(failures)
    print(f"\n{passed}/{total_checks} checks passed")
    for failure in failures:
        print(f"  FAILED  {failure}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
