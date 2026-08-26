from pathlib import Path
from backend.app.adapters.messaging.simulator import SimulatorAdapter
from backend.app.adapters.property.company_csv import CompanyListingCsvAdapter
from backend.app.agents.reply_extractor import extract_facts
from backend.app.agents.requirement_agent import (
    parse_max_budget_followup,
    parse_requirement,
)
from backend.app.domain.listing import Listing, ListingCard
from backend.app.domain.search_policy import UserSearchPolicy, merge_search_policies
from backend.app.outreach.outreach_manager import prepare_outreach
from backend.app.persistence.database import store
from backend.app.property.filter import filter_listings
from backend.app.property.card_view import build_listing_cards
from backend.app.property.ranker import rank_listings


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
    return {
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
    return {
        "session_id": session_id,
        "policy": policy,
        "reply": f"{len(ranked)} approved listings match the basic requirements. The top {min(5, len(ranked))} are ready for outreach.",
        "listings": _listing_cards(ranked[:5]),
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


def start_outreach(listing_ids: list[str]) -> dict:
    messaging = SimulatorAdapter()
    sent: list[dict] = []
    blocked: list[str] = []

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
            blocked.append(listing_id)
            continue
        result = messaging.send_message(contact.phone, message)
        store.messages.setdefault(listing_id, []).append({"sender": "Agent", "body": message, "delivery": result})
        sent.append({"listing_id": listing_id, "outreach": session, "delivery": result})
    return {"sent": sent, "blocked": blocked}


def ingest_demo_reply(listing_id: str, message_id: str, text: str) -> dict:
    listing = store.listings[listing_id]
    facts = extract_facts(listing_id, message_id, text, listing.monthly_rent)
    store.messages.setdefault(listing_id, []).append({"sender": "Contact", "body": text, "message_id": message_id})
    store.facts.setdefault(listing_id, []).extend(facts)
    return {"listing_id": listing_id, "facts": facts}


def _known_fields_from_csv(listing_id: str) -> set[str]:
    row = store.raw_rows.get(listing_id, {})
    known = {field for field in ["cooking_allowed", "visitors_allowed", "utility_fee", "laundry_frequency", "fridge_usage", "shared_bathroom_count"] if row.get(field)}
    if row.get("deposit_amount"):
        known.add("deposit_amount")
    if row.get("additional_photo_url"):
        known.add("additional_photo")
    return known
