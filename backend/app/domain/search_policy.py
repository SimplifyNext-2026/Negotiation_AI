from pydantic import BaseModel


class AreaPolicy(BaseModel):
    names: list[str] = []
    max_mrt_minutes: int | None = None


class RentPolicy(BaseModel):
    min_monthly: int | None = None
    max_monthly: int | None = None
    currency: str = "SGD"


class HardConstraints(BaseModel):
    cooking_allowed: bool | None = None


class Preferences(BaseModel):
    visitors_allowed: bool | None = None
    utility_fee_known: bool = True
    deposit_amount_visible: bool = True
    additional_room_photos: bool = True


class UserSearchPolicy(BaseModel):
    area: AreaPolicy = AreaPolicy()
    rent: RentPolicy = RentPolicy()
    hard_constraints: HardConstraints = HardConstraints()
    preferences: Preferences = Preferences()
    unknowns_to_ask: list[str] = []
    needs_max_budget: bool = False


def merge_search_policies(
    current: UserSearchPolicy,
    update: UserSearchPolicy,
) -> UserSearchPolicy:
    """Merge fields explicitly discovered in a new chat turn."""
    merged = current.model_copy(deep=True)

    if update.area.names:
        merged.area.names = list(update.area.names)
    if update.area.max_mrt_minutes is not None:
        merged.area.max_mrt_minutes = update.area.max_mrt_minutes

    if update.rent.min_monthly is not None:
        merged.rent.min_monthly = update.rent.min_monthly
    if update.rent.max_monthly is not None:
        merged.rent.max_monthly = update.rent.max_monthly
    if update.rent.currency:
        merged.rent.currency = update.rent.currency

    if update.hard_constraints.cooking_allowed is not None:
        merged.hard_constraints.cooking_allowed = (
            update.hard_constraints.cooking_allowed
        )
    if update.preferences.visitors_allowed is not None:
        merged.preferences.visitors_allowed = update.preferences.visitors_allowed

    if update.unknowns_to_ask:
        merged.unknowns_to_ask = list(update.unknowns_to_ask)

    merged.needs_max_budget = merged.rent.max_monthly is None
    return merged
