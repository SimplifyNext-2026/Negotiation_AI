from backend.app.domain.listing import Listing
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
