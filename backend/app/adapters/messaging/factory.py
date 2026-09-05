from backend.app.adapters.messaging.base import MessagingAdapter
from backend.app.adapters.messaging.simulator import SimulatedWhatsAppAdapter
from backend.app.config import Settings


def build_messaging_adapter(settings: Settings) -> MessagingAdapter:
    return SimulatedWhatsAppAdapter(response_delay_ms=settings.simulator_response_delay_ms)
