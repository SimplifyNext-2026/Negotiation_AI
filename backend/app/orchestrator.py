import hmac
import json
import logging
import re
from datetime import datetime, timezone
from pathlib import Path
from backend.app.adapters.messaging.base import (
    MessagingAdapter,
    MessagingConfigurationError,
    MessagingSendError,
)
from backend.app.adapters.messaging.factory import build_messaging_adapter
from backend.app.adapters.messaging.whatsapp_cloud import normalize_phone_number
from backend.app.adapters.property.company_csv import CompanyListingCsvAdapter
from backend.app.agents.reply_extractor import extract_facts
from backend.app.agents.requirement_agent import (
    RequirementAgent,
    RequirementParsingError,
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
from backend.app.domain.imports import CompanyListingImport
from backend.app.domain.living_condition import LivingConditionField
from backend.app.domain.outreach import OutreachStatus
from backend.app.events.event_bus import event_bus
from backend.app.domain.search_policy import UserSearchPolicy, merge_search_policies
from backend.app.outreach.consent_service import can_contact
from backend.app.outreach.outreach_manager import prepare_outreach
from backend.app.persistence.database import store
from backend.app.property.filter import filter_listings
from backend.app.property.card_view import build_listing_cards
from backend.app.property.ranker import rank_listings
from backend.app.property.policy_matching import evaluate_policy_match
from backend.app.whatsapp.delivery_status import normalize_delivery_status
from backend.app.whatsapp.parser import (
    InboundWhatsAppMessage,
    ParsedWhatsAppPayload,
    WhatsAppDeliveryUpdate,
)


logger = logging.getLogger(__name__)


def import_listings(path: Path, permission_reference: str) -> dict:
    with store.state_lock:
        return _import_listings(path, permission_reference)


def seed_listings_if_needed(path: Path, permission_reference: str) -> dict:
    """Import the approved CSV once, then describe the existing import instead.

    The frontend calls this on every page load, including the reload that
    recovers a session after a backend restart. Reimporting would rewrite the
    listing, contact, consent and raw-row tables on each of those loads, so an
    already-seeded database is summarised from stored state instead. Use
    reset_demo_state to deliberately reseed from the CSV.
    """
    with store.state_lock:
        import_record = store.import_record
        if import_record is None:
            return _import_listings(path, permission_reference)
        return _stored_import_summary(import_record)


def _stored_import_summary(import_record: CompanyListingImport) -> dict:
    invalid_row_count = import_record.row_count - import_record.valid_row_count
    listing_count = len(store.listings)
    consent_count = len(store.consents)
    return {
        "status": "ready" if invalid_row_count == 0 else "partial",
        "import_id": import_record.import_id,
        "row_count": import_record.row_count,
        "valid_row_count": import_record.valid_row_count,
        "invalid_row_count": invalid_row_count,
        "listing_count": listing_count,
        "contact_count": len(store.contacts),
        "consent_count": consent_count,
        "consents_attached": consent_count == listing_count,
        "validation_errors": store.validation_errors,
    }


def _import_listings(path: Path, permission_reference: str) -> dict:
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


def reset_demo_state(
    seed_path: Path | None = None,
    *,
    include_demo_replies: bool = False,
    replies_path: Path | None = None,
) -> dict:
    """Restore persisted demo data without restarting the application."""

    with store.state_lock:
        store.reset()
        import_summary = import_listings(
            seed_path or settings.data_dir / settings.default_csv,
            "company-approval-seed",
        )
        replies_summary = (
            apply_demo_replies(replies_path)
            if include_demo_replies
            else None
        )
    return {
        "demo_only": True,
        "import_summary": import_summary,
        "demo_replies": replies_summary,
    }


def handle_chat(
    session_id: str,
    message: str,
    *,
    requirement_agent: RequirementAgent | None = None,
) -> dict:
    existing_policy = store.search_policies.get(session_id)

    if _is_greeting_only(message):
        current_policy = existing_policy or UserSearchPolicy()
        current_listings = (
            list_session_listings(session_id)[:5]
            if existing_policy is not None and not existing_policy.needs_max_budget
            else []
        )
        reply = (
            "Hi! Your current rental search is still active. Tell me what you would "
            "like to change or ask about."
            if existing_policy is not None
            else "Hi! Tell me your preferred area, monthly budget, and any living requirements."
        )
        return {
            "session_id": session_id,
            "policy": current_policy,
            "reply": reply,
            "listings": current_listings,
            "activity": ["Greeting received", "Ready for rental requirements"],
        }

    policy_update, parser_source = _parse_chat_requirement(message, requirement_agent)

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
            "activity": [
                _parsed_activity(parser_source),
                "Rent range clarification requested",
            ],
        }

    if policy.needs_max_budget:
        return {
            "session_id": session_id,
            "policy": policy,
            "reply": "The maximum monthly rent is missing. What is your upper budget?",
            "listings": [],
            "activity": [
                _parsed_activity(parser_source),
                "Maximum budget requested",
            ],
        }

    matches = filter_listings(
        list(store.listings.values()),
        policy,
        raw_rows=store.raw_rows,
        facts=store.facts,
    )
    ranked = rank_listings(
        matches,
        policy,
        raw_rows=store.raw_rows,
        facts=store.facts,
    )
    selected = ranked[:5]
    confirmed_count = 0
    verification_count = 0
    for listing in ranked:
        match = evaluate_policy_match(
            listing,
            policy,
            raw_row=store.raw_rows.get(listing.listing_id),
            facts=store.facts.get(listing.listing_id),
        )
        if match.verification_fields:
            verification_count += 1
        else:
            confirmed_count += 1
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
        "reply": _search_reply(
            policy,
            total=len(ranked),
            selected=len(selected),
            confirmed=confirmed_count,
            needs_verification=verification_count,
        ),
        "listings": _listing_cards(selected),
        "activity": [
            *_parser_notice(parser_source),
            "Approved CSV checked",
            f"{len(ranked)} listings matched",
            f"{min(5, len(ranked))} outreach candidates selected",
        ],
    }


def _is_greeting_only(message: str) -> bool:
    normalized = re.sub(r"[\s,.!?~]+", " ", message.casefold()).strip()
    return normalized in {
        "hi",
        "hello",
        "hey",
        "good morning",
        "good afternoon",
        "good evening",
        "안녕",
        "안녕하세요",
    }


def list_session_listings(session_id: str | None = None) -> list[ListingCard]:
    listings = list(store.listings.values())
    if session_id is not None:
        policy = store.search_policies.get(session_id)
        if policy is None or policy.needs_max_budget:
            return []
        listings = filter_listings(
            listings,
            policy,
            raw_rows=store.raw_rows,
            facts=store.facts,
        )
    else:
        policy = UserSearchPolicy()

    return _listing_cards(
        rank_listings(
            listings,
            policy,
            raw_rows=store.raw_rows,
            facts=store.facts,
        )
    )


PARSER_CLAUDE = "claude"
PARSER_FALLBACK = "fallback"
PARSER_DETERMINISTIC = "deterministic"


def _parsed_activity(source: str) -> str:
    """Name the parser that produced the policy in a clarification turn."""
    if source == PARSER_CLAUDE:
        return "Requirement parsed by Claude"
    if source == PARSER_FALLBACK:
        return "Requirement parsed by fallback (Claude unavailable)"
    return "Requirement parsed"


def _parser_notice(source: str) -> list[str]:
    """Announce the parser only when Claude is configured for this deployment."""
    if source == PARSER_DETERMINISTIC:
        return []
    return [_parsed_activity(source)]


def _parse_chat_requirement(
    message: str,
    requirement_agent: RequirementAgent | None,
) -> tuple[UserSearchPolicy, str]:
    deterministic = parse_requirement(message)
    if requirement_agent is None:
        return deterministic, PARSER_DETERMINISTIC
    try:
        llm_policy = requirement_agent.parse_search(message)
    except RequirementParsingError:
        logger.warning("Natural-language parser failed; using deterministic fallback")
        return deterministic, PARSER_FALLBACK
    return _apply_deterministic_signals(llm_policy, deterministic), PARSER_CLAUDE


def _apply_deterministic_signals(
    llm_policy: UserSearchPolicy,
    deterministic: UserSearchPolicy,
) -> UserSearchPolicy:
    """Keep the two deterministic signals that add value; let Claude own the rest.

    The regex parser matches keywords positionally and cannot read negation, so
    letting it override every field turns "not Clementi" into a Clementi search
    and "I don't need cooking" into a cooking hard constraint. It still earns two
    narrow overrides: exact rent-direction semantics, and area alias expansion,
    which broadens recall (Clementi also matches West Coast and Clementi New Town).
    Alias expansion only applies when both parsers agree on the same place.
    """
    protected = UserSearchPolicy()
    protected.rent = deterministic.rent.model_copy(deep=True)
    if _may_expand(llm_policy.area.names, deterministic.area.names):
        protected.area.names = list(deterministic.area.names)
    if _may_expand(llm_policy.area.mrt_names, deterministic.area.mrt_names):
        protected.area.mrt_names = list(deterministic.area.mrt_names)
    return merge_search_policies(llm_policy, protected)


def _may_expand(llm_names: list[str], deterministic_names: list[str]) -> bool:
    """Allow the alias list through unless it contradicts what Claude understood."""
    if not deterministic_names:
        return False
    if not llm_names:
        return True
    return any(
        llm_name.casefold() in alias.casefold()
        or alias.casefold() in llm_name.casefold()
        for llm_name in llm_names
        for alias in deterministic_names
    )


def _search_reply(
    policy: UserSearchPolicy,
    *,
    total: int,
    selected: int,
    confirmed: int,
    needs_verification: int,
) -> str:
    understood: list[str] = []
    if policy.area.names:
        understood.append("Area: " + ", ".join(policy.area.names))
    if policy.area.mrt_names:
        understood.append("MRT: " + ", ".join(policy.area.mrt_names))
    if policy.area.max_mrt_minutes is not None:
        understood.append(f"MRT walk: up to {policy.area.max_mrt_minutes} minutes")
    if policy.rent.min_monthly is not None or policy.rent.max_monthly is not None:
        minimum = (
            f"S${policy.rent.min_monthly:,}"
            if policy.rent.min_monthly is not None
            else "no minimum"
        )
        maximum = (
            f"S${policy.rent.max_monthly:,}"
            if policy.rent.max_monthly is not None
            else "no maximum"
        )
        understood.append(f"Monthly rent: {minimum}–{maximum}")
    if policy.room_type is not None:
        understood.append("Room type: " + policy.room_type.replace("_", " ").title())
    if policy.move_in_date is not None:
        understood.append("Move-in: " + policy.move_in_date)
    if policy.lease_duration_months is not None:
        understood.append(f"Lease: {policy.lease_duration_months} months")
    constraints = policy.hard_constraints
    if constraints.cooking_allowed is not None:
        understood.append(
            "Cooking: " + ("required" if constraints.cooking_allowed else "not allowed")
        )
    if constraints.furnished is not None:
        understood.append(
            "Furnishing: " + ("furnished required" if constraints.furnished else "unfurnished")
        )
    if constraints.min_bedrooms is not None:
        understood.append(f"Bedrooms: at least {constraints.min_bedrooms}")
    if constraints.min_bathrooms is not None:
        understood.append(f"Bathrooms: at least {constraints.min_bathrooms}")
    visitor_value = constraints.visitors_allowed
    if visitor_value is not None:
        understood.append(
            "Visitors: " + ("required" if visitor_value else "not allowed")
        )
    elif policy.preferences.visitors_allowed is not None:
        understood.append(
            "Visitors: "
            + ("preferred" if policy.preferences.visitors_allowed else "not preferred")
        )

    summary = "\n".join(f"- {item}" for item in understood)
    if total:
        result = (
            f"{total} approved listings match the basic requirements. "
            f"{confirmed} are confirmed against every requested hard condition; "
            f"{needs_verification} still need one or more facts verified. "
            f"Showing the top {selected} ranked from the actual results."
        )
    else:
        result = (
            "0 approved listings match the basic requirements. "
            "Tell me which hard condition you would like to change."
        )

    optional_labels = {
        "move_in_date": "move-in date",
        "lease_duration": "lease duration",
        "room_type": "room type",
    }
    optional_unknowns = [
        optional_labels[item]
        for item in policy.unknowns_to_ask
        if item in optional_labels
    ]
    clarification = ""
    if optional_unknowns:
        clarification = (
            "\n\nTo narrow the results further, what should I use for "
            + ", ".join(optional_unknowns)
            + "? You can also leave these open."
        )
    prefix = f"I understood:\n{summary}\n\n" if summary else ""
    return prefix + result + clarification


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
    live_test = (
        settings.messaging_mode.strip().casefold() == "whatsapp_cloud"
        and settings.whatsapp_live_test_mode
    )
    if live_test:
        _validate_live_test_outreach(listing_ids)
        with store.state_lock:
            existing = _existing_live_test_result(listing_ids[0])
            if existing is not None:
                return existing
            return _start_outreach(listing_ids, session_id, messaging)
    return _start_outreach(listing_ids, session_id, messaging)


def _start_outreach(
    listing_ids: list[str],
    session_id: str | None,
    messaging: MessagingAdapter | None,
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


def _validate_live_test_outreach(listing_ids: list[str]) -> None:
    if len(listing_ids) != 1:
        raise MessagingConfigurationError(
            "WhatsApp live-test mode requires exactly one listing"
        )

    configured_listing = (settings.whatsapp_live_test_listing_id or "").strip()
    configured_recipient = (settings.whatsapp_live_test_recipient or "").strip()
    if not configured_listing or not configured_recipient:
        raise MessagingConfigurationError(
            "WhatsApp live-test listing and recipient must be configured"
        )
    if listing_ids[0] != configured_listing:
        raise MessagingConfigurationError(
            "Requested listing is not allowed in WhatsApp live-test mode"
        )

    contact = store.contacts.get(configured_listing)
    if contact is None:
        raise MessagingConfigurationError(
            "Configured WhatsApp live-test listing has no contact"
        )
    consent = store.consents.get(contact.contact_id)
    if not contact.whatsapp_available or not can_contact(consent, "WHATSAPP"):
        raise MessagingConfigurationError(
            "Configured WhatsApp live-test contact does not have authorized consent"
        )
    try:
        actual = normalize_phone_number(contact.phone)
        expected = normalize_phone_number(configured_recipient)
    except MessagingSendError as exc:
        raise MessagingConfigurationError(
            "WhatsApp live-test recipient configuration is invalid"
        ) from exc
    if not hmac.compare_digest(actual, expected):
        raise MessagingConfigurationError(
            "Selected contact is not the configured WhatsApp live-test recipient"
        )


def _existing_live_test_result(listing_id: str) -> dict | None:
    outreach = store.outreach.get(listing_id)
    if outreach is None:
        return None
    no_consent = [listing_id] if outreach.status == OutreachStatus.NO_CONSENT else []
    waiting = (
        [listing_id]
        if outreach.status
        in {
            OutreachStatus.WAITING_FOR_REPLY,
            OutreachStatus.FOLLOW_UP_REQUIRED,
            OutreachStatus.REPLIED,
        }
        else []
    )
    blocked = [] if no_consent or waiting else [listing_id]
    return {
        "sent": [],
        "failed": [],
        "blocked": blocked,
        "no_consent": no_consent,
        "waiting": waiting,
    }


def process_whatsapp_webhook(
    payload: ParsedWhatsAppPayload,
    expected_phone_number_id: str | None = None,
) -> dict:
    summary = {
        "processed_messages": 0,
        "duplicate_messages": 0,
        "ignored_messages": payload.ignored_count,
        "delivery_updates": 0,
        "duplicate_delivery_updates": 0,
    }
    for message in payload.messages:
        if not store.claim_webhook_message(message.message_id):
            summary["duplicate_messages"] += 1
            continue
        try:
            if (
                expected_phone_number_id
                and message.phone_number_id != expected_phone_number_id
            ):
                store.complete_webhook_message(message.message_id, "IGNORED_PHONE_ID")
                summary["ignored_messages"] += 1
                continue
            listing_id = _route_whatsapp_message(message)
            if listing_id is None:
                store.complete_webhook_message(message.message_id, "UNROUTABLE")
                summary["ignored_messages"] += 1
                logger.warning(
                    "WhatsApp message could not be routed message_id=%s",
                    message.message_id,
                )
                continue
            result = ingest_inbound_reply(
                listing_id,
                message.message_id,
                message.text,
                received_at=message.received_at,
                channel="WHATSAPP_CLOUD",
                reply_to_message_id=message.reply_to_message_id,
            )
            store.complete_webhook_message(message.message_id, "PROCESSED")
            if result["duplicate"]:
                summary["duplicate_messages"] += 1
            else:
                summary["processed_messages"] += 1
        except Exception:
            store.release_webhook_message(message.message_id)
            raise

    for update in payload.delivery_updates:
        if (
            expected_phone_number_id
            and update.phone_number_id != expected_phone_number_id
        ):
            summary["ignored_messages"] += 1
            continue
        normalized_status = normalize_delivery_status(update.status)
        if normalized_status == "UNKNOWN":
            summary["ignored_messages"] += 1
            continue
        if not store.claim_webhook_delivery(
            update.message_id, normalized_status, update.occurred_at
        ):
            summary["duplicate_delivery_updates"] += 1
            continue
        try:
            applied = apply_whatsapp_delivery_update(update)
            store.complete_webhook_delivery(
                update.message_id,
                normalized_status,
                update.occurred_at,
                "PROCESSED" if applied else "UNROUTABLE",
            )
            if applied:
                summary["delivery_updates"] += 1
            else:
                summary["ignored_messages"] += 1
        except Exception:
            store.release_webhook_delivery(
                update.message_id, normalized_status, update.occurred_at
            )
            raise
    return summary


def apply_whatsapp_delivery_update(update: WhatsAppDeliveryUpdate) -> bool:
    normalized_status = normalize_delivery_status(update.status)
    if normalized_status == "UNKNOWN":
        return False

    for listing_id in store.messages:
        messages = store.messages.get(listing_id, [])
        for index, message in enumerate(messages):
            if (
                message.message_id != update.message_id
                or message.direction != MessageDirection.OUTBOUND
            ):
                continue
            messages[index] = message.model_copy(
                update={
                    "delivery_status": normalized_status,
                    "delivery_updated_at": update.occurred_at,
                }
            )
            store.messages[listing_id] = messages
            if normalized_status == "FAILED":
                outreach = store.outreach.get(listing_id)
                if outreach is not None:
                    outreach.status = OutreachStatus.FAILED
                    store.outreach[listing_id] = outreach
            event_bus.publish(
                "MESSAGE_DELIVERY_UPDATED",
                {
                    "listing_id": listing_id,
                    "message_id": update.message_id,
                    "status": normalized_status,
                    "error_codes": update.error_codes,
                },
            )
            logger.info(
                "WhatsApp delivery updated listing_id=%s message_id=%s status=%s",
                listing_id,
                update.message_id,
                normalized_status,
            )
            return True
    return False


def _route_whatsapp_message(message: InboundWhatsAppMessage) -> str | None:
    if message.reply_to_message_id:
        contextual_matches = _listings_for_outbound_message(
            message.reply_to_message_id
        )
        if len(contextual_matches) == 1:
            return contextual_matches[0]
        if len(contextual_matches) > 1:
            return None

    sender_phone = _phone_digits(message.from_phone)
    contact_matches = [
        contact.listing_id
        for contact in store.contacts.values()
        if _phone_digits(contact.phone) == sender_phone
    ]
    if len(contact_matches) == 1:
        return contact_matches[0]
    active_matches = [
        listing_id
        for listing_id in contact_matches
        if (
            (outreach := store.outreach.get(listing_id)) is not None
            and outreach.status
            in {OutreachStatus.WAITING_FOR_REPLY, OutreachStatus.FOLLOW_UP_REQUIRED}
        )
    ]
    return active_matches[0] if len(active_matches) == 1 else None


def _listings_for_outbound_message(message_id: str) -> list[str]:
    return [
        listing_id
        for listing_id in store.messages
        if any(
            message.message_id == message_id
            and message.direction == MessageDirection.OUTBOUND
            for message in store.messages.get(listing_id, [])
        )
    ]


def _phone_digits(value: str) -> str:
    return "".join(character for character in value if character.isdigit())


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
    return ingest_inbound_reply(
        listing_id,
        message_id,
        text,
        received_at=verified_at,
        channel="WHATSAPP_SIMULATOR",
    )


def ingest_inbound_reply(
    listing_id: str,
    message_id: str,
    text: str,
    received_at: str | None = None,
    channel: str | None = None,
    reply_to_message_id: str | None = None,
) -> dict:
    listing = store.listings[listing_id]
    timestamp = received_at or datetime.now(timezone.utc).isoformat()
    messages = store.messages.get(listing_id, [])
    if any(message.message_id == message_id for message in messages):
        return {
            "listing_id": listing_id,
            "facts": [],
            "follow_up_required": _sync_listing_reply_state(listing_id),
            "duplicate": True,
        }
    facts = extract_facts(
        listing_id,
        message_id,
        text,
        listing.monthly_rent,
        timestamp,
    )
    messages.append(
        ConversationMessage(
            message_id=message_id,
            sender=ConversationSender.CONTACT,
            direction=MessageDirection.INBOUND,
            body=text,
            message_type="REPLY",
            created_at=timestamp,
            channel=channel,
            reply_to_message_id=reply_to_message_id,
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
    if follow_up_required and not previously_required_review:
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
        "duplicate": False,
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
