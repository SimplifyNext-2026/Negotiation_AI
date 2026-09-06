from concurrent.futures import ThreadPoolExecutor

from backend.app.orchestrator import reset_demo_state, start_outreach, ingest_demo_reply
from backend.app.negotiation.worker import tick
from backend.app.persistence.database import store


def setup_function():
    store.reset()
    reset_demo_state()


def teardown_function():
    store.reset()


def test_concurrent_duplicate_starts_preserve_one_outreach():
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(lambda _: start_outreach(["CSV_001"]), range(4)))
    assert sum(len(r["sent"]) for r in results) == 1
    assert all(not r["failed"] for r in results)
    assert len(store.messages["CSV_001"]) == 1
    assert store.outreach["CSV_001"].status == "WAITING_FOR_REPLY"


def test_worker_completes_outreach_with_linked_facts_once():
    start_outreach(["CSV_001"])
    tick()
    messages = store.messages["CSV_001"]
    assert [m.direction for m in messages] == ["outbound", "inbound"]
    outbound, inbound = messages
    assert inbound.reply_to_message_id == outbound.message_id
    assert inbound.listing_id == outbound.listing_id == "CSV_001"
    assert inbound.contact_id == outbound.contact_id == store.contacts["CSV_001"].contact_id
    assert inbound.conversation_id == outbound.conversation_id
    assert store.facts["CSV_001"]
    assert any(f.source_message_id == inbound.message_id for f in store.facts["CSV_001"])
    assert store.outreach["CSV_001"].status != "WAITING_FOR_REPLY"
    before = ([m.model_dump() for m in messages], [f.model_dump() for f in store.facts["CSV_001"]])
    start_outreach(["CSV_001"])
    tick()
    assert before == ([m.model_dump() for m in store.messages["CSV_001"]],
                      [f.model_dump() for f in store.facts["CSV_001"]])


def test_manual_reply_replaces_pending_and_repeated_fixture_is_idempotent():
    start_outreach(["CSV_001"])
    text = "Cooking allowed. Utilities are $80 per month."
    ingest_demo_reply("CSV_001", "FIXTURE_REPLY", text)
    assert "CSV_001" not in store.pending_replies
    tick()
    before = len(store.messages["CSV_001"]), len(store.facts["CSV_001"])
    ingest_demo_reply("CSV_001", "FIXTURE_REPLY", text)
    tick()
    assert (len(store.messages["CSV_001"]), len(store.facts["CSV_001"])) == before


def test_pending_outreach_survives_new_store_and_reset_clears_all_state():
    from backend.app.orchestrator import advance_outreach_replies
    from backend.app.persistence.database import SQLiteStore
    start_outreach(["CSV_002"])
    restored = SQLiteStore(store.database_path)
    assert "CSV_002" in restored.pending_replies
    advance_outreach_replies(restored)
    assert len(restored.messages["CSV_002"]) >= 2
    assert len(restored.utility_followups) == 1
    restored_again = SQLiteStore(store.database_path)
    advance_outreach_replies(restored_again)
    assert len(restored_again.utility_followups) == 1
    reset_demo_state()
    assert len(store.contacts) == len(store.listings) == 50
    for table in ("messages", "facts", "outreach", "pending_replies", "utility_followups",
                  "negotiations", "deals", "broker_states", "offers"):
        assert len(getattr(store, table)) == 0


def test_search_and_card_refresh_use_bounded_sqlite_connections(monkeypatch):
    from backend.app.orchestrator import handle_chat, list_session_listings
    from backend.app.persistence import database
    original = database.sqlite3.connect
    connections = []

    def counted(*args, **kwargs):
        connections.append(True)
        return original(*args, **kwargs)

    monkeypatch.setattr(database.sqlite3, "connect", counted)
    result = handle_chat("SNAPSHOT", "Clementi under S$1400")
    assert result["listings"]
    assert len(connections) <= 3
    connections.clear()
    cards = list_session_listings("SNAPSHOT")
    assert [card.listing_id for card in cards[:5]] == [card.listing_id for card in result["listings"]]
    assert len(connections) == 1


def test_duplicate_followup_preparation_reuses_one_linked_draft():
    from backend.app.api.conversations import create_follow_up, FollowUpRequest
    start_outreach(["CSV_003"])
    tick()
    first = create_follow_up("CSV_003", FollowUpRequest())
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(lambda _: create_follow_up("CSV_003", FollowUpRequest()), range(4)))
    drafts = [m for m in store.messages["CSV_003"] if m.message_type == "FOLLOW_UP"]
    assert len(drafts) == 1
    assert drafts[0].listing_id == "CSV_003"
    assert drafts[0].contact_id == store.contacts["CSV_003"].contact_id
    assert drafts[0].conversation_id == "CSV_003"
    assert all(result == first for result in results)
