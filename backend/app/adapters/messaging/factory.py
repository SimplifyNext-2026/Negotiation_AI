from backend.app.adapters.messaging.base import (
    MessagingAdapter,
    MessagingConfigurationError,
)
from backend.app.adapters.messaging.simulator import SimulatorAdapter
from backend.app.adapters.messaging.whatsapp_cloud import WhatsAppCloudAdapter
from backend.app.config import Settings


def build_messaging_adapter(settings: Settings) -> MessagingAdapter:
    mode = settings.messaging_mode.strip().casefold()
    if mode == "simulator":
        return SimulatorAdapter()
    if mode == "whatsapp_cloud":
        return WhatsAppCloudAdapter(
            access_token=settings.whatsapp_access_token,
            phone_number_id=settings.whatsapp_phone_number_id,
            graph_api_version=settings.whatsapp_graph_api_version,
        )
    raise MessagingConfigurationError(
        "MESSAGING_MODE must be either 'simulator' or 'whatsapp_cloud'"
    )
