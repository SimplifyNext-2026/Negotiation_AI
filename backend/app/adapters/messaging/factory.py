from backend.app.adapters.messaging.base import MessagingAdapter
from backend.app.adapters.messaging.simulator import SimulatedWhatsAppAdapter
from backend.app.config import Settings
from backend.app.persistence.database import SQLiteStore, store


def build_messaging_adapter(settings: Settings, persistence: SQLiteStore = store) -> MessagingAdapter:
    return SimulatedWhatsAppAdapter(persistence, response_delay_ms=settings.simulator_response_delay_ms)
