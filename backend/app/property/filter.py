from collections.abc import Iterable

from backend.app.domain.listing import Listing, ListingState, SearchListing
from backend.app.domain.policy import UserPolicy
from backend.app.domain.search_policy import UserSearchPolicy
from backend.app.domain.living_condition import LivingConditionFact
from backend.app.property.policy_matching import evaluate_policy_match


def filter_listings(
    listings: list[Listing],
    policy: UserSearchPolicy,
    *,
    raw_rows: dict[str, dict[str, str]] | None = None,
    facts: dict[str, list[LivingConditionFact]] | None = None,
) -> list[Listing]:
    matches: list[Listing] = []
    for listing in listings:
        result = evaluate_policy_match(
            listing,
            policy,
            raw_row=(raw_rows or {}).get(listing.listing_id),
            facts=(facts or {}).get(listing.listing_id),
        )
        if not result.eligible:
            continue
        state = (
            ListingState.MATCHED
            if listing.state
            in {
                ListingState.IMPORTED,
                ListingState.VALIDATED,
                ListingState.MATCHED,
                ListingState.OUTREACH_READY,
            }
            else listing.state
        )
        updated = listing.model_copy(update={"state": state})
        matches.append(updated)
    return matches


def search_listing_satisfies_policy(
    listing: SearchListing, policy: UserPolicy
) -> bool:
    constraints = policy.hard_constraints

    if constraints.max_rent is not None and listing.rent > constraints.max_rent:
        return False
    if (
        constraints.min_bedrooms is not None
        and listing.bedrooms < constraints.min_bedrooms
    ):
        return False
    if (
        constraints.min_bathrooms is not None
        and listing.bathrooms < constraints.min_bathrooms
    ):
        return False
    if constraints.furnished is not None and listing.furnished != constraints.furnished:
        return False
    if constraints.available_from is not None:
        if listing.available_from is None:
            return False
        if listing.available_from > constraints.available_from:
            return False
    return True


def filter_search_listings(
    listings: Iterable[SearchListing], policy: UserPolicy
) -> list[SearchListing]:
    return [
        listing
        for listing in listings
        if search_listing_satisfies_policy(listing, policy)
    ]
