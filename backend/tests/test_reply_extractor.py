import pytest

from backend.app.agents.reply_extractor import extract_facts
from backend.app.domain.living_condition import LivingConditionField


STAMP = "2026-08-28T01:02:03+00:00"


def facts(text: str, rent: int | None = 1250):
    return {fact.field: fact for fact in extract_facts("L1", "M1", text, rent, STAMP)}


def test_numbers_are_scoped_to_their_semantic_fields():
    result = facts("Visitors before 10pm. Utilities around $80. Deposit is $2,500. Bathroom shared by 4.")
    assert result[LivingConditionField.VISITORS_ALLOWED].normalized_value == "BEFORE_22_00"
    assert result[LivingConditionField.UTILITY_FEE].value == 80
    assert result[LivingConditionField.DEPOSIT_AMOUNT].value == 2500
    assert result[LivingConditionField.SHARED_BATHROOM_COUNT].value == 4


def test_fields_can_share_a_clause_without_number_contamination():
    result = facts("Utilities $90 and bathroom shared by 4")
    assert result[LivingConditionField.UTILITY_FEE].value == 90
    assert result[LivingConditionField.SHARED_BATHROOM_COUNT].value == 4


@pytest.mark.parametrize(("text", "field", "value", "normalized", "follow_up"), [
    ("Cooking is allowed", LivingConditionField.COOKING_ALLOWED, True, True, False),
    ("Yes, you can cook", LivingConditionField.COOKING_ALLOWED, True, True, False),
    ("요리 가능해요", LivingConditionField.COOKING_ALLOWED, True, True, False),
    ("No cooking", LivingConditionField.COOKING_ALLOWED, False, False, False),
    ("Cooking depends on landlord approval", LivingConditionField.COOKING_ALLOWED, "cooking depends on landlord approval", None, True),
    ("Only light cooking", LivingConditionField.COOKING_ALLOWED, "Only light cooking", "LIGHT_COOKING_ONLY", True),
    ("Visitors are allowed", LivingConditionField.VISITORS_ALLOWED, True, True, False),
    ("No visitors", LivingConditionField.VISITORS_ALLOWED, False, False, False),
    ("Visitors depend on approval", LivingConditionField.VISITORS_ALLOWED, "visitors depend on approval", None, True),
    ("Utility fee is $100/month", LivingConditionField.UTILITY_FEE, 100, "MONTHLY_FIXED", False),
    ("Utilities are around $80", LivingConditionField.UTILITY_FEE, 80, "MONTHLY_ESTIMATE", False),
    ("Utilities included", LivingConditionField.UTILITY_FEE, "included", "FIXED_INCLUDED", False),
    ("Utilities separate", LivingConditionField.UTILITY_FEE, "separate", "USAGE_BASED", True),
    ("Pay utilities based on usage", LivingConditionField.UTILITY_FEE, "usage-based", "USAGE_BASED", True),
    ("Laundry twice a week", LivingConditionField.LAUNDRY_FREQUENCY, "2 times per week", "2 times per week", False),
    ("Washing machine can be used 3 times weekly", LivingConditionField.LAUNDRY_FREQUENCY, "3 times per week", "3 times per week", False),
    ("Laundry usage depends on landlord", LivingConditionField.LAUNDRY_FREQUENCY, "laundry usage depends on landlord", None, True),
    ("You can use one shelf in the fridge", LivingConditionField.FRIDGE_USAGE, "one shelf", "one shelf", False),
    ("No fridge space", LivingConditionField.FRIDGE_USAGE, "No fridge space", "NONE", False),
    ("Fridge usage depends", LivingConditionField.FRIDGE_USAGE, "fridge usage depends", None, True),
    ("Bathroom shared by 3 people", LivingConditionField.SHARED_BATHROOM_COUNT, 3, 3, False),
    ("Private bathroom", LivingConditionField.SHARED_BATHROOM_COUNT, 0, "PRIVATE", False),
    ("Not sure how many people share the bathroom", LivingConditionField.SHARED_BATHROOM_COUNT, "not sure how many people share the bathroom", None, True),
    ("I will send a photo tonight", LivingConditionField.ADDITIONAL_PHOTO_STATUS, "PROMISED", "PROMISED", False),
    ("Here is the latest room photo", LivingConditionField.ADDITIONAL_PHOTO_STATUS, "AVAILABLE", "AVAILABLE", False),
    ("Maybe photos later", LivingConditionField.ADDITIONAL_PHOTO_STATUS, "maybe photos later", None, True),
    ("The room is still available", LivingConditionField.AVAILABILITY, True, "AVAILABLE_CONFIRMED", False),
    ("It has been rented", LivingConditionField.AVAILABILITY, False, "UNAVAILABLE", False),
    ("The room should be available", LivingConditionField.AVAILABILITY, "the room should be available", None, True),
])
def test_supported_clear_and_ambiguous_semantics(text, field, value, normalized, follow_up):
    fact = facts(text)[field]
    assert fact.value == value
    assert fact.normalized_value == normalized
    assert fact.needs_follow_up is follow_up
    assert fact.source_message_id == "M1"
    assert fact.verified_at == STAMP


def test_utility_range_is_preserved_and_requires_follow_up():
    fact = facts("Utilities are usually between $60 and $90")[LivingConditionField.UTILITY_FEE]
    assert fact.value == [60, 90]
    assert fact.normalized_value == "MONTHLY_RANGE"
    assert fact.needs_follow_up


def test_deposit_basis_and_calculated_amount_are_both_preserved():
    fact = facts("Bathroom shared by 3 people. Deposit is two months.")[LivingConditionField.DEPOSIT_AMOUNT]
    assert fact.value == 2500
    assert fact.normalized_value == "2 months x S$1250"
    assert fact.deposit_basis_months == 2
    assert fact.calculated_amount == 2500
    assert fact.amount_is_calculated


def test_deposit_basis_without_rent_is_not_falsely_confirmed_as_amount():
    fact = facts("Deposit is two months", None)[LivingConditionField.DEPOSIT_AMOUNT]
    assert fact.value is None
    assert fact.deposit_basis_months == 2
    assert fact.calculated_amount is None
    assert fact.needs_follow_up


def test_explicit_deposit_amount_is_not_marked_calculated():
    fact = facts("Visitors before 10pm and deposit is $2,500")[LivingConditionField.DEPOSIT_AMOUNT]
    assert fact.value == 2500
    assert fact.deposit_basis_months is None
    assert not fact.amount_is_calculated


def test_photo_availability_does_not_create_room_availability():
    result = facts("Additional photos are available")
    assert result[LivingConditionField.ADDITIONAL_PHOTO_STATUS].normalized_value == "AVAILABLE"
    assert LivingConditionField.AVAILABILITY not in result


def test_room_and_photo_availability_can_both_be_extracted():
    result = facts("The room is still available. Additional photos are available.")
    assert result[LivingConditionField.AVAILABILITY].normalized_value == "AVAILABLE_CONFIRMED"
    assert result[LivingConditionField.ADDITIONAL_PHOTO_STATUS].normalized_value == "AVAILABLE"


def test_missing_fields_do_not_create_placeholder_facts():
    assert facts("Thanks for replying") == {}


def test_explicit_confidence_is_higher_than_ambiguous_confidence():
    clear = facts("Visitors are allowed")[LivingConditionField.VISITORS_ALLOWED]
    ambiguous = facts("Visitors depend on approval")[LivingConditionField.VISITORS_ALLOWED]
    assert clear.confidence > ambiguous.confidence
