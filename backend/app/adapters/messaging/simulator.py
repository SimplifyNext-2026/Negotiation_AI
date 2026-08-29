from backend.app.adapters.messaging.base import DeliveryResult, MessagingAdapter


class SimulatorAdapter(MessagingAdapter):
    channel = "WHATSAPP_SIMULATOR"

    def send_message(self, contact_phone: str, message: str) -> DeliveryResult:
        return DeliveryResult(
            message_id=f"SIM_{contact_phone[-4:]}",
            status="SENT",
            channel=self.channel,
            body=message,
        )
