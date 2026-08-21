class EventBus:
    def __init__(self) -> None:
        self.events: list[dict] = []

    def publish(self, event_type: str, payload: dict) -> None:
        self.events.append({"type": event_type, "payload": payload})


event_bus = EventBus()
