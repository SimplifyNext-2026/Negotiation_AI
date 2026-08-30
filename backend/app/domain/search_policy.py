from typing import Literal

from pydantic import BaseModel, Field


class AreaPolicy(BaseModel):
    names: list[str] = Field(default_factory=list)
    mrt_names: list[str] = Field(default_factory=list)
    max_mrt_minutes: int | None = None


class RentPolicy(BaseModel):
    min_monthly: int | None = None
    max_monthly: int | None = None
    currency: str = "SGD"


class HardConstraints(BaseModel):
    cooking_allowed: bool | None = None
    visitors_allowed: bool | None = None
    furnished: bool | None = None
    min_bedrooms: int | None = Field(default=None, ge=0)
    min_bathrooms: int | None = Field(default=None, ge=0)


class Preferences(BaseModel):
    visitors_allowed: bool | None = None
    utility_fee_known: bool = True
    deposit_amount_visible: bool = True
    additional_room_photos: bool = True


RoomType = Literal["COMMON_ROOM", "MASTER_ROOM", "STUDIO"]


class UserSearchPolicy(BaseModel):
    area: AreaPolicy = Field(default_factory=AreaPolicy)
    rent: RentPolicy = Field(default_factory=RentPolicy)
    room_type: RoomType | None = None
    move_in_date: str | None = None
    lease_duration_months: int | None = None
    hard_constraints: HardConstraints = Field(default_factory=HardConstraints)
    preferences: Preferences = Field(default_factory=Preferences)
    unknowns_to_ask: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    needs_max_budget: bool = False


def merge_search_policies(
    current: UserSearchPolicy,
    update: UserSearchPolicy,
) -> UserSearchPolicy:
    """Merge fields explicitly discovered in a new chat turn."""
    merged = current.model_copy(deep=True)

    if update.area.names:
        merged.area.names = list(update.area.names)
    if update.area.mrt_names:
        merged.area.mrt_names = list(update.area.mrt_names)
    if update.area.max_mrt_minutes is not None:
        merged.area.max_mrt_minutes = update.area.max_mrt_minutes

    if update.rent.min_monthly is not None:
        merged.rent.min_monthly = update.rent.min_monthly
    if update.rent.max_monthly is not None:
        merged.rent.max_monthly = update.rent.max_monthly
    if update.rent.currency:
        merged.rent.currency = update.rent.currency

    if update.room_type is not None:
        merged.room_type = update.room_type
    if update.move_in_date is not None:
        merged.move_in_date = update.move_in_date
    if update.lease_duration_months is not None:
        merged.lease_duration_months = update.lease_duration_months

    if update.hard_constraints.cooking_allowed is not None:
        merged.hard_constraints.cooking_allowed = (
            update.hard_constraints.cooking_allowed
        )
    if update.hard_constraints.visitors_allowed is not None:
        merged.hard_constraints.visitors_allowed = (
            update.hard_constraints.visitors_allowed
        )
    if update.hard_constraints.furnished is not None:
        merged.hard_constraints.furnished = update.hard_constraints.furnished
    if update.hard_constraints.min_bedrooms is not None:
        merged.hard_constraints.min_bedrooms = update.hard_constraints.min_bedrooms
    if update.hard_constraints.min_bathrooms is not None:
        merged.hard_constraints.min_bathrooms = update.hard_constraints.min_bathrooms
    if update.preferences.visitors_allowed is not None:
        merged.preferences.visitors_allowed = update.preferences.visitors_allowed

    merged.needs_max_budget = merged.rent.max_monthly is None
    merged.warnings = _range_warnings(merged)
    merged.unknowns_to_ask = _unknowns(merged)
    return merged


def finalize_search_policy(policy: UserSearchPolicy) -> UserSearchPolicy:
    """Derive follow-up metadata after deterministic extraction or merging."""
    policy.needs_max_budget = policy.rent.max_monthly is None
    policy.warnings = _range_warnings(policy)
    policy.unknowns_to_ask = _unknowns(policy)
    return policy


def _range_warnings(policy: UserSearchPolicy) -> list[str]:
    minimum = policy.rent.min_monthly
    maximum = policy.rent.max_monthly
    if minimum is not None and maximum is not None and minimum > maximum:
        return [
            f"Minimum monthly rent S${minimum:,} exceeds maximum monthly rent S${maximum:,}."
        ]
    return []


def _unknowns(policy: UserSearchPolicy) -> list[str]:
    unknowns: list[str] = []
    if policy.rent.max_monthly is None:
        unknowns.append("max_monthly_rent")
    if policy.move_in_date is None:
        unknowns.append("move_in_date")
    if policy.lease_duration_months is None:
        unknowns.append("lease_duration")
    if policy.room_type is None:
        unknowns.append("room_type")
    if policy.warnings:
        unknowns.append("rent_range")
    return unknowns
