import asyncio

from fastapi.testclient import TestClient

from backend.app.api.websocket import event_stream
from backend.app.events.event_bus import EventBus, event_bus
from backend.app.main import app
from backend.app.persistence.database import store


client = TestClient(app)


def setup_function() -> None:
    store.reset()


def teardown_function() -> None:
    store.reset()


def test_event_bus_publish_reaches_subscriber() -> None:
    async def scenario() -> None:
        bus = EventBus()
        subscription = bus.subscribe()
        bus.publish("FACT_EXTRACTED", {"fact_id": "FACT_1"})
        event = await asyncio.wait_for(subscription.queue.get(), timeout=1)
        assert event.type == "FACT_EXTRACTED"
        assert event.payload == {"fact_id": "FACT_1"}

    asyncio.run(scenario())


def test_event_bus_fans_out_and_preserves_order() -> None:
    async def scenario() -> None:
        bus = EventBus()
        first = bus.subscribe()
        second = bus.subscribe()
        for sequence in range(3):
            bus.publish("MESSAGE_RECEIVED", {"sequence": sequence})

        for subscription in (first, second):
            events = [
                await asyncio.wait_for(subscription.queue.get(), timeout=1)
                for _ in range(3)
            ]
            assert [event.payload["sequence"] for event in events] == [0, 1, 2]

    asyncio.run(scenario())


def test_event_bus_unsubscribe_removes_subscriber() -> None:
    async def scenario() -> None:
        bus = EventBus()
        subscription = bus.subscribe()
        assert bus.subscriber_count == 1
        bus.unsubscribe(subscription)
        assert bus.subscriber_count == 0
        bus.publish("MESSAGE_SENT", {})
        await asyncio.sleep(0)
        assert subscription.queue.empty()

    asyncio.run(scenario())


def test_sse_sends_ready_then_domain_events_and_cleans_up() -> None:
    class ConnectedRequest:
        async def is_disconnected(self) -> bool:
            return False

    async def scenario() -> None:
        initial_count = event_bus.subscriber_count
        response = await event_stream(ConnectedRequest())  # type: ignore[arg-type]
        iterator = response.body_iterator
        ready = await asyncio.wait_for(anext(iterator), timeout=1)
        assert ready == 'event: READY\ndata: {"status":"connected"}\n\n'
        assert event_bus.subscriber_count == initial_count + 1

        event_bus.publish("MESSAGE_RECEIVED", {"listing_id": "CSV_001"})
        domain_event = await asyncio.wait_for(anext(iterator), timeout=1)
        assert domain_event == (
            'event: MESSAGE_RECEIVED\n'
            'data: {"listing_id":"CSV_001"}\n\n'
        )

        await iterator.aclose()
        assert event_bus.subscriber_count == initial_count

    asyncio.run(scenario())


def test_import_and_search_emit_architecture_events() -> None:
    async def scenario() -> None:
        subscription = event_bus.subscribe()
        assert client.post("/api/imports/seed").status_code == 200
        search = client.post(
            "/api/chat",
            json={"session_id": "SESSION_EVENTS", "message": "Clementi under S$1,400"},
        )
        assert search.status_code == 200
        await asyncio.sleep(0)
        events = _drain(subscription)
        imported = [event for event in events if event.type == "LISTINGS_IMPORTED"]
        matched = [event for event in events if event.type == "LISTING_MATCHED"]
        assert imported[0].payload["listing_count"] == 50
        assert matched
        assert all(event.payload["session_id"] == "SESSION_EVENTS" for event in matched)
        assert all(event.payload["listing_id"] for event in matched)
        event_bus.unsubscribe(subscription)

    asyncio.run(scenario())


def test_outreach_emits_started_and_sent_events() -> None:
    assert client.post("/api/imports/seed").status_code == 200

    async def scenario() -> None:
        subscription = event_bus.subscribe()
        response = client.post(
            "/api/outreach/start",
            json={
                "session_id": "SESSION_EVENTS",
                "listing_ids": ["CSV_001"],
                "channel": "SIMULATOR",
            },
        )
        assert response.status_code == 200
        await asyncio.sleep(0)
        events = _drain(subscription)
        assert [event.type for event in events] == ["OUTREACH_STARTED", "MESSAGE_SENT"]
        assert all(event.payload["listing_id"] == "CSV_001" for event in events)
        assert all(event.payload["session_id"] == "SESSION_EVENTS" for event in events)
        assert events[1].payload["message_id"]
        event_bus.unsubscribe(subscription)

    asyncio.run(scenario())


def test_demo_reply_emits_message_fact_and_review_events() -> None:
    assert client.post("/api/imports/seed").status_code == 200

    async def scenario() -> None:
        subscription = event_bus.subscribe()
        response = client.post(
            "/api/outreach/demo-reply",
            json={
                "listing_id": "CSV_002",
                "message_id": "MSG_EVENTS_REVIEW",
                "text": "Utilities are separate. Visitors depend on approval.",
            },
        )
        assert response.status_code == 200
        await asyncio.sleep(0)
        events = _drain(subscription)
        event_types = [event.type for event in events]
        assert event_types[0] == "MESSAGE_RECEIVED"
        assert event_types.count("FACT_EXTRACTED") == len(response.json()["facts"])
        assert event_types[-2:] == ["FOLLOW_UP_REQUIRED", "USER_REVIEW_REQUIRED"]
        fact_events = [event for event in events if event.type == "FACT_EXTRACTED"]
        assert all(event.payload["fact_id"] for event in fact_events)
        assert all(event.payload["field"] for event in fact_events)
        event_bus.unsubscribe(subscription)

    asyncio.run(scenario())


def test_demo_reply_emits_photo_and_availability_events() -> None:
    assert client.post("/api/imports/seed").status_code == 200

    async def scenario() -> None:
        subscription = event_bus.subscribe()
        response = client.post(
            "/api/outreach/demo-reply",
            json={
                "listing_id": "CSV_001",
                "message_id": "MSG_EVENTS_SPECIAL",
                "text": "The room is still available. Additional photos are available.",
            },
        )
        assert response.status_code == 200
        await asyncio.sleep(0)
        events = _drain(subscription)
        event_types = [event.type for event in events]
        assert "NEW_PHOTO_RECEIVED" in event_types
        assert "AVAILABILITY_CONFIRMED" in event_types
        photo = next(event for event in events if event.type == "NEW_PHOTO_RECEIVED")
        availability = next(event for event in events if event.type == "AVAILABILITY_CONFIRMED")
        assert photo.payload["field"] == "ADDITIONAL_PHOTO_STATUS"
        assert availability.payload["field"] == "AVAILABILITY"
        event_bus.unsubscribe(subscription)

    asyncio.run(scenario())


def _drain(subscription) -> list:
    events = []
    while not subscription.queue.empty():
        events.append(subscription.queue.get_nowait())
    return events


def test_photo_availability_does_not_emit_room_availability_event() -> None:
    async def scenario() -> None:
        subscription = event_bus.subscribe()
        assert client.post("/api/imports/seed").status_code == 200
        response = client.post("/api/outreach/demo-reply", json={
            "listing_id": "CSV_001", "message_id": "MSG_PHOTO_ONLY",
            "text": "Additional photos are available.",
        })
        assert response.status_code == 200
        await asyncio.sleep(0)
        events = _drain(subscription)
        event_types = [event.type for event in events]
        assert "NEW_PHOTO_RECEIVED" in event_types
        assert "AVAILABILITY_CONFIRMED" not in event_types
        event_bus.unsubscribe(subscription)

    asyncio.run(scenario())
