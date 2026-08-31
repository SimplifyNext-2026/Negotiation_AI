import json

import pytest
from pydantic import ValidationError

from backend.app.domain.living_conditions import FridgeUsage
from backend.app.domain.policy import SoftPreferences, UserPolicy
from backend.tests.search_factories import make_search_listing


def test_invalid_search_listing_values_are_rejected() -> None:
    with pytest.raises(ValidationError):
        make_search_listing(rent=-1)
    with pytest.raises(ValidationError):
        make_search_listing(bedrooms=-1)
    with pytest.raises(ValidationError):
        make_search_listing(sqft=0)


def test_binding_acceptance_is_never_enabled() -> None:
    assert UserPolicy().negotiation_authority.binding_acceptance is False
    with pytest.raises(ValidationError, match="not supported"):
        UserPolicy.model_validate(
            {"negotiation_authority": {"binding_acceptance": True}}
        )


def test_policy_schema_is_structured_output_compatible() -> None:
    schema_json = json.dumps(UserPolicy.model_json_schema())
    assert "exclusiveMinimum" not in schema_json
    assert '"minimum": 1' in schema_json


def test_living_condition_preferences_are_validated() -> None:
    preferences = SoftPreferences(
        target_utility_fee=120,
        target_deposit_amount=3200,
        preferred_fridge_usage="PRIVATE",
    )
    assert preferences.preferred_fridge_usage is FridgeUsage.PRIVATE
    with pytest.raises(ValidationError):
        SoftPreferences(target_deposit_amount=-1)
