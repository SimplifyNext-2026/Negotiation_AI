from enum import Enum
from typing import Any
from pydantic import BaseModel


class LivingConditionField(str, Enum):
    COOKING_ALLOWED = "COOKING_ALLOWED"
    VISITORS_ALLOWED = "VISITORS_ALLOWED"
    UTILITY_FEE = "UTILITY_FEE"
    MONTHLY_RENT = "MONTHLY_RENT"
    DEPOSIT_AMOUNT = "DEPOSIT_AMOUNT"
    LOCATION = "LOCATION"
    MRT_DISTANCE = "MRT_DISTANCE"
    LAUNDRY_FREQUENCY = "LAUNDRY_FREQUENCY"
    FRIDGE_USAGE = "FRIDGE_USAGE"
    SHARED_BATHROOM_COUNT = "SHARED_BATHROOM_COUNT"
    AVAILABILITY = "AVAILABILITY"
    ADDITIONAL_PHOTO_STATUS = "ADDITIONAL_PHOTO_STATUS"


class LivingConditionFact(BaseModel):
    fact_id: str
    listing_id: str
    field: LivingConditionField
    value: Any
    normalized_value: Any | None = None
    source_type: str
    source_message_id: str | None = None
    confidence: float
    verified_at: str
    needs_follow_up: bool = False
    auto_follow_up_pending: bool = False
    deposit_basis_months: int | None = None
    calculated_amount: int | None = None
    amount_is_calculated: bool = False
