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
