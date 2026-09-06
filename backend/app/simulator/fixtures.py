"""Add synthetic broker listings without replacing existing searches or conversations."""
from backend.app.adapters.property.company_csv import CompanyListingCsvAdapter
from backend.app.config import settings
from backend.app.persistence.database import store


def seed_broker_listings() -> None:
    from backend.app.orchestrator import seed_listings_if_needed
    seed_listings_if_needed(settings.data_dir / settings.default_csv, "company-approval-seed")
    result = CompanyListingCsvAdapter().import_listings(
        settings.project_root / "backend" / "data" / "simulator_listings.csv", "local-demo")
    if result['errors']:
        raise ValueError(f"Invalid simulator listings: {result['errors']}")
    with store.state_lock:
        for listing, contact, consent, row in zip(result['listings'], result['contacts'], result['consents'], result['raw_rows']):
            if listing.listing_id not in store.listings:
                store.listings[listing.listing_id] = listing
                store.contacts[listing.listing_id] = contact
                store.consents[contact.contact_id] = consent
                store.raw_rows[listing.listing_id] = row
