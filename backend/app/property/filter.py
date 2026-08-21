from backend.app.domain.listing import Listing, ListingState
from backend.app.domain.search_policy import UserSearchPolicy


def filter_listings(listings: list[Listing], policy: UserSearchPolicy) -> list[Listing]:
    matches: list[Listing] = []
    for listing in listings:
        if policy.rent.min_monthly and listing.monthly_rent < policy.rent.min_monthly:
            continue
        if policy.rent.max_monthly and listing.monthly_rent > policy.rent.max_monthly:
            continue
        if policy.area.names and not _matches_area(listing, policy.area.names):
            continue
        updated = listing.model_copy(update={"state": ListingState.MATCHED})
        matches.append(updated)
    return matches


def _matches_area(listing: Listing, area_names: list[str]) -> bool:
    haystack = f"{listing.address} {listing.nearest_mrt} {listing.title}".lower()
    return any(area.lower() in haystack for area in area_names)
