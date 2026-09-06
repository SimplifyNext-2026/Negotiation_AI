from datetime import datetime, timezone
from backend.app.domain.contact import Contact
from backend.app.domain.consent import ConsentRecord
from backend.app.domain.listing import Listing
from backend.app.domain.outreach import OutreachSession, OutreachStatus
from backend.app.outreach.consent_service import can_contact
from backend.app.outreach.message_renderer import render_initial_message
from backend.app.outreach.question_builder import build_questions


def prepare_outreach(listing: Listing, contact: Contact, consent: ConsentRecord | None, known_fields: set[str]) -> tuple[OutreachSession, str | None]:
    if not contact.messaging_available or not can_contact(consent, "SIMULATOR"):
        return (
            OutreachSession(
                outreach_id=f"OUT_{listing.listing_id}",
                listing_id=listing.listing_id,
                contact_id=contact.contact_id,
                channel="SIMULATOR",
                status=OutreachStatus.NO_CONSENT,
                questions_sent=0,
            ),
            None,
        )

    questions = build_questions(listing, known_fields)
    message = render_initial_message(listing, questions)
    return (
        OutreachSession(
            outreach_id=f"OUT_{listing.listing_id}",
            listing_id=listing.listing_id,
            contact_id=contact.contact_id,
            channel="SIMULATOR",
            status=OutreachStatus.WAITING_FOR_REPLY,
            questions_sent=len(questions),
            last_message_at=datetime.now(timezone.utc).isoformat(),
        ),
        message,
    )
