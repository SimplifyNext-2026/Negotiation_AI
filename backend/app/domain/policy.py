from datetime import date

from pydantic import BaseModel, Field, model_validator

from backend.app.domain.living_conditions import FridgeUsage
from backend.app.domain.negotiation import NegotiationAuthority


class HardConstraints(BaseModel):
    """Mandatory requirements for the deterministic mock-search pipeline."""

    max_rent: int | None = Field(default=None, ge=1)
    min_bedrooms: int | None = Field(default=None, ge=0)
    min_bathrooms: int | None = Field(default=None, ge=0)
    furnished: bool | None = None
    available_from: date | None = None


class SoftPreferences(BaseModel):
    """Desirable attributes used only to rank qualified mock listings."""

    max_mrt_minutes: int | None = Field(default=None, ge=0)
    target_rent: int | None = Field(default=None, ge=1)
    preferred_property_names: list[str] = Field(default_factory=list)
    preferred_areas: list[str] = Field(default_factory=list)
    min_sqft: int | None = Field(default=None, ge=1)
    cooking_allowed: bool | None = None
    visitors_allowed: bool | None = None
    target_utility_fee: int | None = Field(default=None, ge=0)
    target_deposit_amount: int | None = Field(default=None, ge=0)
    min_laundry_frequency_per_week: int | None = Field(default=None, ge=0)
    preferred_fridge_usage: FridgeUsage | None = None
    max_shared_bathroom_count: int | None = Field(default=None, ge=0)
    preferred_available_from: date | None = None
    additional_photos_available: bool | None = None


class UserPolicy(BaseModel):
    hard_constraints: HardConstraints = Field(default_factory=HardConstraints)
    soft_preferences: SoftPreferences = Field(default_factory=SoftPreferences)
    negotiation_authority: NegotiationAuthority = Field(
        default_factory=NegotiationAuthority
    )

    @model_validator(mode="after")
    def binding_acceptance_is_not_supported(self) -> "UserPolicy":
        if self.negotiation_authority.binding_acceptance:
            raise ValueError("binding_acceptance is not supported in this MVP")
        return self
