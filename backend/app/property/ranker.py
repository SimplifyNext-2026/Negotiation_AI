from collections.abc import Callable, Iterable

from backend.app.domain.listing import Listing, RankedSearchListing, SearchListing
from backend.app.domain.policy import SoftPreferences, UserPolicy
from backend.app.domain.search_policy import UserSearchPolicy


def rank_listings(listings: list[Listing], policy: UserSearchPolicy) -> list[Listing]:
    ranked: list[Listing] = []
    for listing in listings:
        score = 50
        reasons: list[str] = []
        if listing.mrt_minutes is not None and listing.mrt_minutes <= 10:
            score += 15
            reasons.append("Near MRT")
        if listing.deposit.amount:
            score += 10
            reasons.append("Deposit visible")
        if policy.rent.max_monthly:
            distance_from_budget = policy.rent.max_monthly - listing.monthly_rent
            if distance_from_budget >= 0:
                score += min(15, distance_from_budget // 20)
                reasons.append("Within stated budget")
        if listing.available_from:
            score += 10
            reasons.append("Availability date present")
        ranked.append(listing.model_copy(update={"score": score, "ranking_reasons": reasons}))
    return sorted(ranked, key=lambda item: item.score, reverse=True)


class SearchListingRanker:
    """Explainable deterministic ranking over supplied mock-search preferences."""

    BASE_WEIGHTS = {
        "rent": 25.0,
        "mrt": 15.0,
        "preference": 10.0,
        "size": 8.0,
        "utility": 6.0,
        "deposit": 6.0,
        "cooking": 5.0,
        "visitors": 5.0,
        "laundry": 4.0,
        "fridge": 4.0,
        "shared_bathrooms": 4.0,
        "availability": 5.0,
        "additional_photos": 3.0,
    }
    RENT_COST_FACTOR = 10.0
    MRT_DISTANCE_FACTOR = 50.0

    def rank(
        self, listings: Iterable[SearchListing], policy: UserPolicy
    ) -> list[RankedSearchListing]:
        ranked = [self.score(listing, policy) for listing in listings]
        ranked.sort(
            key=lambda item: (
                -item.score,
                item.listing.rent,
                item.listing.listing_id,
            )
        )
        return ranked

    def score(
        self, listing: SearchListing, policy: UserPolicy
    ) -> RankedSearchListing:
        scorers = self._active_scorers(policy.soft_preferences)
        if not scorers:
            return RankedSearchListing(
                listing=listing, score=0.0, score_breakdown={}
            )

        total_weight = sum(self.BASE_WEIGHTS[name] for name in scorers)
        breakdown: dict[str, float] = {}
        weighted_total = 0.0
        for name, scorer in scorers.items():
            criterion_score = _bounded(scorer(listing))
            breakdown[name] = round(criterion_score, 2)
            weighted_total += (
                criterion_score * self.BASE_WEIGHTS[name] / total_weight
            )

        return RankedSearchListing(
            listing=listing,
            score=round(_bounded(weighted_total), 2),
            score_breakdown=breakdown,
        )

    def _active_scorers(
        self, preferences: SoftPreferences
    ) -> dict[str, Callable[[SearchListing], float]]:
        scorers: dict[str, Callable[[SearchListing], float]] = {}

        if preferences.target_rent is not None:
            target = preferences.target_rent
            scorers["rent"] = lambda listing: 100.0 - (
                self.RENT_COST_FACTOR * listing.rent / target
            )

        if preferences.max_mrt_minutes is not None:
            preferred_max = preferences.max_mrt_minutes

            def mrt_score(listing: SearchListing) -> float:
                if listing.mrt_minutes is None:
                    return 0.0
                if preferred_max == 0:
                    return 100.0 if listing.mrt_minutes == 0 else 0.0
                return 100.0 - (
                    self.MRT_DISTANCE_FACTOR * listing.mrt_minutes / preferred_max
                )

            scorers["mrt"] = mrt_score

        if preferences.preferred_property_names or preferences.preferred_areas:
            names = [value.casefold() for value in preferences.preferred_property_names]
            areas = [value.casefold() for value in preferences.preferred_areas]

            def preference_score(listing: SearchListing) -> float:
                property_name = listing.property_name.casefold()
                location = f"{listing.address} {listing.title}".casefold()
                return 100.0 if (
                    any(name in property_name for name in names)
                    or any(area in location for area in areas)
                ) else 0.0

            scorers["preference"] = preference_score

        if preferences.min_sqft is not None:
            minimum = preferences.min_sqft

            def size_score(listing: SearchListing) -> float:
                if listing.sqft is None:
                    return 0.0
                return 100.0 * listing.sqft / minimum

            scorers["size"] = size_score

        if preferences.target_utility_fee is not None:
            target = preferences.target_utility_fee
            scorers["utility"] = lambda listing: _cost_fit_score(
                listing.utility_fee, target, self.RENT_COST_FACTOR
            )

        if preferences.target_deposit_amount is not None:
            target = preferences.target_deposit_amount
            scorers["deposit"] = lambda listing: _cost_fit_score(
                listing.deposit_amount, target, self.RENT_COST_FACTOR
            )

        if preferences.cooking_allowed is not None:
            desired = preferences.cooking_allowed
            scorers["cooking"] = lambda listing: _exact_match_score(
                listing.cooking_allowed, desired
            )

        if preferences.visitors_allowed is not None:
            desired = preferences.visitors_allowed
            scorers["visitors"] = lambda listing: _exact_match_score(
                listing.visitors_allowed, desired
            )

        if preferences.min_laundry_frequency_per_week is not None:
            minimum = preferences.min_laundry_frequency_per_week

            def laundry_score(listing: SearchListing) -> float:
                if listing.laundry_frequency_per_week is None:
                    return 0.0
                if minimum == 0:
                    return 100.0
                return 100.0 * listing.laundry_frequency_per_week / minimum

            scorers["laundry"] = laundry_score

        if preferences.preferred_fridge_usage is not None:
            desired = preferences.preferred_fridge_usage
            scorers["fridge"] = lambda listing: _exact_match_score(
                listing.fridge_usage, desired
            )

        if preferences.max_shared_bathroom_count is not None:
            preferred_max = preferences.max_shared_bathroom_count

            def shared_bathrooms_score(listing: SearchListing) -> float:
                if listing.shared_bathroom_count is None:
                    return 0.0
                if preferred_max == 0:
                    return 100.0 if listing.shared_bathroom_count == 0 else 0.0
                return 100.0 - (
                    self.MRT_DISTANCE_FACTOR
                    * listing.shared_bathroom_count
                    / preferred_max
                )

            scorers["shared_bathrooms"] = shared_bathrooms_score

        if preferences.preferred_available_from is not None:
            preferred_date = preferences.preferred_available_from

            def availability_score(listing: SearchListing) -> float:
                if listing.available_from is None:
                    return 0.0
                return 100.0 if listing.available_from <= preferred_date else 0.0

            scorers["availability"] = availability_score

        if preferences.additional_photos_available is not None:
            desired = preferences.additional_photos_available
            scorers["additional_photos"] = lambda listing: _exact_match_score(
                listing.additional_photos_available, desired
            )

        return scorers


def _bounded(score: float) -> float:
    return max(0.0, min(100.0, score))


def _exact_match_score(actual: object | None, desired: object) -> float:
    if actual is None:
        return 0.0
    return 100.0 if actual == desired else 0.0


def _cost_fit_score(actual: int | None, target: int, cost_factor: float) -> float:
    if actual is None:
        return 0.0
    if target == 0:
        return 100.0 if actual == 0 else 0.0
    return 100.0 - (cost_factor * actual / target)
