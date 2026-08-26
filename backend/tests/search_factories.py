from datetime import date

from backend.app.domain.listing import SearchListing


def make_search_listing(**overrides: object) -> SearchListing:
    data: dict[str, object] = {
        "listing_id": "test-1",
        "source": "test",
        "source_url": None,
        "title": "Test home",
        "property_name": "Test Residences",
        "address": "1 Test Road, Queenstown",
        "rent": 3200,
        "bedrooms": 2,
        "bathrooms": 1,
        "sqft": 700,
        "furnished": True,
        "available_from": date(2026, 8, 1),
        "latitude": 1.3,
        "longitude": 103.8,
        "nearest_mrt": "Queenstown",
        "mrt_minutes": 8,
        "contact_id": "contact-1",
        "description": None,
        "photos": [],
        "cooking_allowed": True,
        "visitors_allowed": True,
        "utility_fee": 120,
        "deposit_amount": 3200,
        "laundry_frequency_per_week": 3,
        "fridge_usage": "PRIVATE",
        "shared_bathroom_count": 0,
        "additional_photos_available": True,
    }
    data.update(overrides)
    return SearchListing.model_validate(data)
