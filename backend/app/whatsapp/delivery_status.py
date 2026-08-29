DELIVERY_STATUSES = {
    "accepted": "ACCEPTED",
    "sent": "SENT",
    "delivered": "DELIVERED",
    "read": "READ",
    "failed": "FAILED",
}


def normalize_delivery_status(status: str) -> str:
    return DELIVERY_STATUSES.get(status.strip().casefold(), "UNKNOWN")
