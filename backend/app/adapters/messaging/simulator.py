class SimulatorAdapter:
    def send_message(self, contact_phone: str, message: str) -> dict:
        return {
            "message_id": f"SIM_{contact_phone[-4:]}",
            "status": "SENT",
            "channel": "WHATSAPP_SIMULATOR",
            "body": message,
        }
