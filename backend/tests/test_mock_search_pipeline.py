from datetime import date
from pathlib import Path

from backend.app.adapters.property.mock import MockPropertyAdapter
from backend.app.domain.policy import HardConstraints, SoftPreferences, UserPolicy
from backend.app.property.filter import (
    filter_search_listings,
    search_listing_satisfies_policy,
)
from backend.app.property.normalizer import SearchListingNormalizer
from backend.app.property.ranker import SearchListingRanker
from backend.app.property.search_service import PropertySearchService
from backend.tests.search_factories import make_search_listing


FIXTURE = Path(__file__).parents[1] / "data" / "listings.json"


def test_search_hard_constraints_filter_failures() -> None:
    policy = UserPolicy(
        hard_constraints=HardConstraints(
            max_rent=3500,
            min_bedrooms=2,
            min_bathrooms=1,
            furnished=True,
        )
    )
    passing = make_search_listing(listing_id="pass")
    listings = [
        passing,
        make_search_listing(listing_id="expensive", rent=3501),
        make_search_listing(listing_id="small", bedrooms=1),
        make_search_listing(listing_id="no-bath", bathrooms=0),
        make_search_listing(listing_id="bare", furnished=False),
    ]
    assert filter_search_listings(listings, policy) == [passing]


def test_search_availability_fails_closed() -> None:
    policy = UserPolicy(
        hard_constraints=HardConstraints(available_from=date(2026, 9, 1))
    )
    assert search_listing_satisfies_policy(
        make_search_listing(available_from=date(2026, 9, 1)), policy
    )
    assert not search_listing_satisfies_policy(
        make_search_listing(available_from=date(2026, 9, 2)), policy
    )
    assert not search_listing_satisfies_policy(
        make_search_listing(available_from=None), policy
    )


def test_search_source_fields_are_normalized() -> None:
    raw = make_search_listing().model_dump(mode="json")
    source_values = {
        "COOKING_ALLOWED": raw.pop("cooking_allowed"),
        "MONTHLY_RENT": raw.pop("rent"),
        "LOCATION": raw.pop("address"),
        "MRT_DISTANCE": raw.pop("mrt_minutes"),
        "FRIDGE_USAGE": raw.pop("fridge_usage"),
    }
    raw.update(source_values)
    listing = SearchListingNormalizer().normalize(raw)
    assert listing.rent == 3200
    assert listing.address == "1 Test Road, Queenstown"
    assert listing.fridge_usage.value == "PRIVATE"


def test_search_ranker_is_explainable_and_deterministic() -> None:
    policy = UserPolicy(
        soft_preferences=SoftPreferences(target_rent=3200, max_mrt_minutes=10)
    )
    near_cheap = make_search_listing(
        listing_id="near-cheap", rent=3100, mrt_minutes=3
    )
    far_expensive = make_search_listing(
        listing_id="far-expensive", rent=3400, mrt_minutes=14
    )
    ranked = SearchListingRanker().rank([far_expensive, near_cheap], policy)
    assert [item.listing.listing_id for item in ranked] == [
        "near-cheap",
        "far-expensive",
    ]
    assert set(ranked[0].score_breakdown) == {"rent", "mrt"}
    assert all(0 <= item.score <= 100 for item in ranked)


def test_end_to_end_mock_search_flow() -> None:
    policy = UserPolicy(
        hard_constraints=HardConstraints(
            max_rent=3500, min_bedrooms=2, furnished=True
        ),
        soft_preferences=SoftPreferences(max_mrt_minutes=10, target_rent=3200),
    )
    result = PropertySearchService(MockPropertyAdapter(FIXTURE)).search_properties(
        policy, limit=5
    )
    assert result.total_found == 25
    assert result.qualified_count == 8
    assert result.shortlisted_count == 5
    assert result.listings[0].listing.listing_id == "SG-002"
