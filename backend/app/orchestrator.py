import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from backend.app.adapters.messaging.base import MessagingAdapter, MessagingSendError
from backend.app.adapters.messaging.factory import build_messaging_adapter
from backend.app.adapters.property.company_csv import CompanyListingCsvAdapter
from backend.app.agents.reply_extractor import extract_facts
from backend.app.agents.requirement_agent import (
    parse_max_budget_followup,
    parse_requirement,
)
from backend.app.config import settings
from backend.app.domain.listing import Listing, ListingCard, ListingState
from backend.app.domain.conversation import (
    ConversationMessage,
    ConversationSender,
    MessageDirection,
)
from backend.app.domain.living_condition import LivingConditionField
from backend.app.domain.outreach import OutreachStatus
from backend.app.events.event_bus import event_bus
from backend.app.domain.search_policy import UserSearchPolicy, merge_search_policies
from backend.app.outreach.outreach_manager import prepare_outreach
from backend.app.persistence.database import store
from backend.app.property.filter import filter_listings
from backend.app.property.card_view import build_listing_cards
from backend.app.property.ranker import rank_listings


logger = logging.getLogger(__name__)


def import_listings(path: Path, permission_reference: str) -> dict:
    adapter = CompanyListingCsvAdapter()
    result = adapter.import_listings(path, permission_reference)
    store.import_record = result["import_record"]
    store.listings = {listing.listing_id: listing for listing in result["listings"]}
    store.contacts = {contact.listing_id: contact for contact in result["contacts"]}
    store.consents = {consent.contact_id: consent for consent in result["consents"]}
    store.raw_rows = {row["listing_id"]: row for row in result["raw_rows"]}
    store.validation_errors = result["errors"]
    import_record = result["import_record"]
    invalid_row_count = import_record.row_count - import_record.valid_row_count
    summary = {
        "status": "ready" if invalid_row_count == 0 else "partial",
        "import_id": import_record.import_id,
        "row_count": import_record.row_count,
        "valid_row_count": import_record.valid_row_count,
        "invalid_row_count": invalid_row_count,
        "listing_count": len(result["listings"]),
        "contact_count": len(result["contacts"]),
        "consent_count": len(result["consents"]),
        "consents_attached": len(result["consents"]) == len(result["listings"]),
        "validation_errors": result["errors"],
    }
    if result["listings"]:
        event_bus.publish(
            "LISTINGS_IMPORTED",
            {
                "import_id": import_record.import_id,
                "listing_count": len(result["listings"]),
                "status": summary["status"],
            },
        )
    return summary


def handle_chat(session_id: str, message: str) -> dict:
    existing_policy = store.search_policies.get(session_id)
    policy_update = parse_requirement(message)

    if (
        existing_policy is not None
        and existing_policy.needs_max_budget
        and policy_update.rent.max_monthly is None
    ):
        policy_update.rent.max_monthly = parse_max_budget_followup(message)

    policy = (
        merge_search_policies(existing_policy, policy_update)
        if existing_policy is not None
        else policy_update
    )
    store.search_policies[session_id] = policy

    if policy.warnings:
        return {
            "session_id": session_id,
            "policy": policy,
            "reply": "The rent range is contradictory. What minimum and maximum monthly rent should I use?",
            "listings": [],
            "activity": ["Requirement parsed", "Rent range clarification requested"],
        }

    if policy.needs_max_budget:
        return {
            "session_id": session_id,
            "policy": policy,
            "reply": "The maximum monthly rent is missing. What is your upper budget?",
            "listings": [],
            "activity": ["Requirement parsed", "Maximum budget requested"],
        }

    matches = filter_listings(list(store.listings.values()), policy)
    ranked = rank_listings(matches, policy)
    selected = ranked[:5]
    for rank, listing in enumerate(selected, start=1):
        event_bus.publish(
            "LISTING_MATCHED",
            {
                "session_id": session_id,
                "listing_id": listing.listing_id,
                "rank": rank,
                "status": listing.state.value,
            },
        )
    return {
        "session_id": session_id,
        "policy": policy,
        "reply": f"{len(ranked)} approved listings match the basic requirements. The top {min(5, len(ranked))} are ready for outreach.",
        "listings": _listing_cards(selected),
        "activity": ["Approved CSV checked", f"{len(ranked)} listings matched", f"{min(5, len(ranked))} outreach candidates selected"],
    }


def list_session_listings(session_id: str | None = None) -> list[ListingCard]:
    listings = list(store.listings.values())
    if session_id is not None:
        policy = store.search_policies.get(session_id)
        if policy is None or policy.needs_max_budget:
            return []
        listings = filter_listings(listings, policy)
    else:
        policy = UserSearchPolicy()

    return _listing_cards(rank_listings(listings, policy))


def _listing_cards(listings: list[Listing]) -> list[ListingCard]:
    return build_listing_cards(
        listings,
        raw_rows=store.raw_rows,
        contacts=store.contacts,
        facts=store.facts,
        outreach=store.outreach,
    )


def start_outreach(
    listing_ids: list[str],
    session_id: str | None = None,
    messaging: MessagingAdapter | None = None,
) -> dict:
    messaging = messaging or build_messaging_adapter(settings)
    sent: list[dict] = []
    failed: list[dict] = []
    blocked: list[str] = []
    no_consent: list[str] = []
    waiting: list[str] = []

    for listing_id in listing_ids:
        listing = store.listings.get(listing_id)
        contact = store.contacts.get(listing_id)
        if not listing or not contact:
            blocked.append(listing_id)
            continue
        consent = store.consents.get(contact.contact_id)
        known_fields = _known_fields_from_csv(listing_id)
        session, message = prepare_outreach(listing, contact, consent, known_fields)
        store.outreach[listing_id] = session
        if not message:
            no_consent.append(listing_id)
            continue
        event_bus.publish(
            "OUTREACH_STARTED",
            {
                "session_id": session_id,
                "listing_id": listing_id,
                "outreach_id": session.outreach_id,
                "status": session.status.value,
            },
        )
        try:
            result = messaging.send_message(contact.phone, message)
        except MessagingSendError as exc:
            session.status = OutreachStatus.FAILED
            store.outreach[listing_id] = session
            messages = store.messages.get(listing_id, [])
            messages.append(
                ConversationMessage(
                    message_id=None,
                    sender=ConversationSender.AGENT,
                    direction=MessageDirection.OUTBOUND,
                    body=message,
                    message_type="INITIAL_OUTREACH",
                    created_at=datetime.now(timezone.utc).isoformat(),
                    delivery_status="FAILED",
                    channel=messaging.channel,
                )
            )
            store.messages[listing_id] = messages
            event_bus.publish(
                "MESSAGE_SEND_FAILED",
                {
                    "session_id": session_id,
                    "listing_id": listing_id,
                    "outreach_id": session.outreach_id,
                    "channel": messaging.channel,
                    "error_code": exc.code,
                },
            )
            logger.warning(
                "Messaging send failed listing_id=%s outreach_id=%s "
                "channel=%s error_code=%s",
                listing_id,
                session.outreach_id,
                messaging.channel,
                exc.code,
            )
            failed.append(
                {
                    "listing_id": listing_id,
                    "outreach": session,
                    "error_code": exc.code,
                    "message": str(exc),
                }
            )
            continue

        delivery = result.model_dump()
        messages = store.messages.get(listing_id, [])
        messages.append(
            ConversationMessage(
                message_id=result.message_id,
                sender=ConversationSender.AGENT,
                direction=MessageDirection.OUTBOUND,
                body=message,
                message_type="INITIAL_OUTREACH",
                created_at=datetime.now(timezone.utc).isoformat(),
                delivery_status=result.status,
                channel=result.channel,
            )
        )
        store.messages[listing_id] = messages
        event_bus.publish(
            "MESSAGE_SENT",
            {
                "session_id": session_id,
                "listing_id": listing_id,
                "message_id": result.message_id,
                "channel": result.channel,
                "status": result.status,
            },
        )
        logger.info(
            "Messaging send accepted listing_id=%s outreach_id=%s "
            "message_id=%s channel=%s status=%s",
            listing_id,
            session.outreach_id,
            result.message_id,
            result.channel,
            result.status,
        )
        sent.append({"listing_id": listing_id, "outreach": session, "delivery": delivery})
        waiting.append(listing_id)
    return {
        "sent": sent,
        "failed": failed,
        "blocked": blocked,
        "no_consent": no_consent,
        "waiting": waiting,
    }


def apply_demo_replies(path: Path | None = None) -> dict:
    reply_path = path or settings.data_dir / settings.demo_replies
    with reply_path.open(encoding="utf-8") as file:
        replies = json.load(file)

    applied: list[str] = []
    skipped: list[str] = []
    follow_up_required: list[str] = []
    updated_listings: list[str] = []
    for index, reply in enumerate(
        sorted(replies, key=lambda item: (item["listing_id"], item["message_id"])),
        start=1,
    ):
        listing_id = reply["listing_id"]
        if listing_id not in store.listings:
            skipped.append(listing_id)
            continue
        result = ingest_demo_reply(
            listing_id,
            reply["message_id"],
            reply["text"],
            verified_at=f"2026-08-21T12:{index:02d}:00+00:00",
        )
        applied.append(listing_id)
        updated_listings.append(listing_id)
        if result["follow_up_required"]:
            follow_up_required.append(listing_id)
    return {
        "applied_count": len(applied),
        "applied": applied,
        "skipped": skipped,
        "updated_listings": updated_listings,
        "follow_up_required": follow_up_required,
    }


def ingest_demo_reply(
    listing_id: str,
    message_id: str,
    text: str,
    verified_at: str | None = None,
) -> dict:
    listing = store.listings[listing_id]
    received_at = verified_at or datetime.now(timezone.utc).isoformat()
    facts = extract_facts(
        listing_id,
        message_id,
        text,
        listing.monthly_rent,
        received_at,
    )
    messages = store.messages.setdefault(listing_id, [])
    is_new_message = not any(message.message_id == message_id for message in messages)
    if is_new_message:
        messages.append(
            ConversationMessage(
                message_id=message_id,
                sender=ConversationSender.CONTACT,
                direction=MessageDirection.INBOUND,
                body=text,
                message_type="REPLY",
                created_at=received_at,
            )
        )
        store.messages[listing_id] = messages
        event_bus.publish(
            "MESSAGE_RECEIVED",
            {
                "listing_id": listing_id,
                "message_id": message_id,
                "status": "received",
            },
        )
    new_fact_ids = {fact.fact_id for fact in facts}
    existing_facts = [
        fact
        for fact in store.facts.get(listing_id, [])
        if fact.fact_id not in new_fact_ids
    ]
    store.facts[listing_id] = [*existing_facts, *facts]
    if is_new_message:
        for fact in facts:
            fact_payload = {
                "listing_id": listing_id,
                "message_id": message_id,
                "fact_id": fact.fact_id,
                "field": fact.field.value,
                "needs_follow_up": fact.needs_follow_up,
            }
            event_bus.publish("FACT_EXTRACTED", fact_payload)
            if (
                fact.field == LivingConditionField.ADDITIONAL_PHOTO_STATUS
                and fact.normalized_value == "AVAILABLE"
            ):
                event_bus.publish("NEW_PHOTO_RECEIVED", fact_payload)
            if (
                fact.field == LivingConditionField.AVAILABILITY
                and fact.normalized_value == "AVAILABLE_CONFIRMED"
            ):
                event_bus.publish("AVAILABILITY_CONFIRMED", fact_payload)
    previously_required_review = listing.state == ListingState.USER_REVIEW
    follow_up_required = _sync_listing_reply_state(listing_id)
    if is_new_message and follow_up_required and not previously_required_review:
        review_payload = {
            "listing_id": listing_id,
            "message_id": message_id,
            "status": ListingState.USER_REVIEW.value,
        }
        event_bus.publish("FOLLOW_UP_REQUIRED", review_payload)
        event_bus.publish("USER_REVIEW_REQUIRED", review_payload)
    return {
        "listing_id": listing_id,
        "facts": facts,
        "follow_up_required": follow_up_required,
    }


def _sync_listing_reply_state(listing_id: str) -> bool:
    listing = store.listings[listing_id]
    outreach = store.outreach.get(listing_id)
    facts = store.facts.get(listing_id, [])
    follow_up_required = any(fact.needs_follow_up for fact in facts)

    if follow_up_required:
        listing.state = ListingState.USER_REVIEW
        if outreach is not None:
            outreach.status = OutreachStatus.FOLLOW_UP_REQUIRED
            outreach.follow_up_required = True
            outreach.follow_up_reason = "One or more reply facts need clarification"
            store.outreach[listing_id] = outreach
        store.listings[listing_id] = listing
        return True

    confirmed_fields = {
        fact.field
        for fact in facts
        if not fact.needs_follow_up
        and fact.field
        not in {
            LivingConditionField.AVAILABILITY,
            LivingConditionField.MONTHLY_RENT,
            LivingConditionField.LOCATION,
            LivingConditionField.MRT_DISTANCE,
        }
    }
    listing.state = (
        ListingState.INFORMATION_COMPLETE
        if len(confirmed_fields) >= 7
        else ListingState.PARTIALLY_CONFIRMED
    )
    if outreach is not None:
        outreach.status = OutreachStatus.REPLIED
        outreach.questions_answered = len(confirmed_fields)
        outreach.follow_up_required = False
        outreach.follow_up_reason = None
        store.outreach[listing_id] = outreach
    store.listings[listing_id] = listing
    return False


def _known_fields_from_csv(listing_id: str) -> set[str]:
    row = store.raw_rows.get(listing_id, {})
    known = {field for field in ["cooking_allowed", "visitors_allowed", "utility_fee", "laundry_frequency", "fridge_usage", "shared_bathroom_count"] if row.get(field)}
    if row.get("deposit_amount"):
        known.add("deposit_amount")
    if row.get("additional_photo_url"):
        known.add("additional_photo")
    return known
