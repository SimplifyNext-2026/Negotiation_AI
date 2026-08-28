import asyncio
from dataclasses import dataclass
from threading import Lock


@dataclass(frozen=True)
class Event:
    type: str
    payload: dict


@dataclass(frozen=True)
class Subscription:
    queue: asyncio.Queue[Event]
    loop: asyncio.AbstractEventLoop


class EventBus:
    """Small process-local fanout bus for the demo's realtime SSE stream."""

    def __init__(self) -> None:
        self._subscribers: set[Subscription] = set()
        self._lock = Lock()

    def publish(self, event_type: str, payload: dict) -> None:
        event = Event(type=event_type, payload=payload)
        with self._lock:
            subscribers = tuple(self._subscribers)
            for subscription in subscribers:
                subscription.loop.call_soon_threadsafe(
                    subscription.queue.put_nowait,
                    event,
                )

    def subscribe(self) -> Subscription:
        subscription = Subscription(
            queue=asyncio.Queue(),
            loop=asyncio.get_running_loop(),
        )
        with self._lock:
            self._subscribers.add(subscription)
        return subscription

    def unsubscribe(self, subscription: Subscription) -> None:
        with self._lock:
            self._subscribers.discard(subscription)

    @property
    def subscriber_count(self) -> int:
        with self._lock:
            return len(self._subscribers)


event_bus = EventBus()
