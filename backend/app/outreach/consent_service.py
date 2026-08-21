from backend.app.domain.consent import ConsentRecord, ConsentStatus


def can_contact(consent: ConsentRecord | None, channel: str) -> bool:
    if consent is None:
        return False
    return (
        consent.status == ConsentStatus.AUTHORIZED
        and consent.channel == channel
        and "RENTAL_INFORMATION_INQUIRY" in consent.scope
    )
