from backend.app.domain.contact import Contact
from backend.app.domain.consent import ConsentRecord, ConsentStatus
from collections.abc import Mapping
from typing import Any

from backend.app.domain.listing import Deposit, Listing, SearchListing


def normalize_listing(row: dict[str, str], import_id: str) -> Listing:
    photos = [row[f"photo_url_{i}"] for i in range(1, 4) if row.get(f"photo_url_{i}")]
    return Listing(
        listing_id=row["listing_id"],
        import_id=import_id,
        source_url=row["listing_url"],
        title=row["title"],
        property_type=row["property_type"],
        room_type=row["room_type"],
        monthly_rent=int(row["monthly_rent"]),
        currency=row["currency"],
        deposit=Deposit(
            amount=int(row["deposit_amount"]),
            currency=row["currency"],
            basis=row["deposit_basis"],
        ),
        address=row["address_or_area"],
        nearest_mrt=row["nearest_mrt"],
        mrt_minutes=int(row["mrt_minutes"]) if row.get("mrt_minutes") else None,
        available_from=row.get("available_from"),
        bedrooms=int(row["bedrooms"]) if row.get("bedrooms") else None,
        bathrooms=int(row["bathrooms"]) if row.get("bathrooms") else None,
        furnished=row.get("furnished"),
        photos=photos,
        last_verified_at=row.get("data_received_at"),
    )


def normalize_contact(row: dict[str, str]) -> Contact:
    return Contact(
        contact_id=f"CONTACT_{row['listing_id']}",
        listing_id=row["listing_id"],
        name=row["contact_name"],
        type=row["contact_type"],
        phone=row["contact_phone"],
        whatsapp_available=row.get("whatsapp_available", "").lower() == "true",
    )


def normalize_consent(row: dict[str, str]) -> ConsentRecord:
    return ConsentRecord(
        consent_id=f"CONSENT_{row['listing_id']}",
        contact_id=f"CONTACT_{row['listing_id']}",
        channel="WHATSAPP",
        status=ConsentStatus.AUTHORIZED,
        scope="RENTAL_INFORMATION_INQUIRY",
        source="COMPANY_CONFIRMATION",
        reference=row["contact_authorization_reference"],
        captured_at=row["data_received_at"],
        notes="Approved for demo outreach",
    )


class SearchListingNormalizer:
    """Converts mock-source records to the deterministic search schema."""

    SOURCE_FIELD_MAP = {
        "COOKING_ALLOWED": "cooking_allowed",
        "VISITORS_ALLOWED": "visitors_allowed",
        "UTILITY_FEE": "utility_fee",
        "MONTHLY_RENT": "rent",
        "DEPOSIT_AMOUNT": "deposit_amount",
        "LOCATION": "address",
        "MRT_DISTANCE": "mrt_minutes",
        "LAUNDRY_FREQUENCY": "laundry_frequency_per_week",
        "FRIDGE_USAGE": "fridge_usage",
        "SHARED_BATHROOM_COUNT": "shared_bathroom_count",
        "AVAILABILITY": "available_from",
        "ADDITIONAL_PHOTO_STATUS": "additional_photos_available",
    }

    def normalize(
        self, raw_listing: SearchListing | Mapping[str, Any]
    ) -> SearchListing:
        if isinstance(raw_listing, SearchListing):
            return raw_listing

        normalized = dict(raw_listing)
        for source_name, canonical_name in self.SOURCE_FIELD_MAP.items():
            if canonical_name not in normalized and source_name in normalized:
                normalized[canonical_name] = normalized[source_name]
        return SearchListing.model_validate(normalized)
