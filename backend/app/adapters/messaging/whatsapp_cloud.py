class WhatsAppCloudAdapter:
    def send_message(self, contact_phone: str, message: str) -> dict:
        raise NotImplementedError("Configure WhatsApp Business API credentials before using this adapter.")
