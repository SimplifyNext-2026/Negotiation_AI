"""Broker wording independent of the simulator's generated templates."""
import pytest

from backend.app.negotiation.offer_interpreter import interpret_offer


@pytest.mark.parametrize('text,rent', [
    ('The owner is agreeable to $3,000/month. Utilities are $80 per month.', 3000),
    ('Rent is $3,000 plus utilities of $80 and a deposit of $6,000.', 3000),
    ('$80 utilities, $3,000 rent, $6,000 deposit.', 3000),
    ('Utilities $80. Rent SGD 3,000 per month.', 3000),
    ('Rent is SGD 3,000 per month.', 3000),
    ('Rent is SGD $3,000 per month.', 3000),
    ('Rent is S$ 3,000 per month.', 3000),
    ('Rent is $3k/month.', 3000),
    ('Rent is SGD 3.25k per month.', 3250),
    ('Rent is $3,000.00/month.', 3000),
    ('Rent $3,000/month; total $3,080 including utilities.', 3000),
    ('Rent $3,000/month, a discount of $200.', 3000),
    ('Asking $3,000. The monthly rent is $3,000.', 3000),
])
def test_monthly_rent_is_separate_from_other_amounts(text, rent):
    offer = interpret_offer(text)
    assert offer.rent == rent
    assert offer.clarification_reason is None


@pytest.mark.parametrize('text', [
    'The owner is not OK at $3,000.',
    "The owner isn't agreeable to $3,000/month.",
    'The owner is no longer open to $3,000.',
    'If the owner is agreeable to $3,000, I will call you.',
    'The owner might be OK at $3,000.',
    'Would $3,000 work for the owner?',
    'The owner has not accepted $3,000.',
    'Rent $3,000. The owner has not agreed.',
])
def test_negated_or_hypothetical_agreement_is_not_a_deal(text):
    assert not interpret_offer(text).agreed


@pytest.mark.parametrize('text', [
    'The owner is agreeable to SGD 3,000/month. Utilities are $80 per month.',
    'OK at S$3,000/month. Subject to contract.',
    'The owner accepted $3,000 per month.',
])
def test_explicit_provisional_agreement(text):
    offer = interpret_offer(text)
    assert offer.agreed
    assert offer.rent == 3000


@pytest.mark.parametrize('text', [
    'Utilities are $80 per month.',
    'Deposit is $6,000.',
    'Rent is $3,000 or $3,200 depending on the lease.',
    'Rent is $3,000–$3,200 per month.',
    'Rent is $750/week.',
    'Rent is $3,000.50 per month.',
    'Rent is $0/month.',
    'Rent is USD 3,000/month.',
    'Rent is US$3,000/month.',
    'Yes, accepted.',
    'Rent $3,000 for 12 months or 24 months.',
    'Rent $3,000 with move-in next Friday.',
])
def test_uncertain_terms_require_clarification(text):
    offer = interpret_offer(text)
    assert offer.clarification_reason
    assert not offer.agreed


@pytest.mark.parametrize('text', [
    'The offer is not rejected.',
    'The owner has not declined the offer.',
    'If the offer is rejected, we will call.',
])
def test_negated_and_hypothetical_rejections(text):
    assert not interpret_offer(text).rejected


def test_explicit_rejection_needs_no_clarification():
    offer = interpret_offer('The owner has declined the offer. No further negotiation.')
    assert offer.rejected
    assert not offer.agreed
    assert offer.clarification_reason is None


@pytest.mark.parametrize('text', ['Rent is USD $3,000/month.', 'Rent is $3,000 per week.'])
def test_non_sgd_or_non_monthly_rent_is_not_used(text):
    offer = interpret_offer(text)
    assert offer.rent is None
    assert offer.clarification_reason


def test_acceptance_of_a_fee_is_not_rent_agreement():
    offer = interpret_offer('Rent is $3,000/month. The owner accepted a deposit of $6,000.')
    assert offer.rent == 3000
    assert not offer.agreed


@pytest.mark.parametrize('deposit', ['Deposit is 2 months.', '2 months deposit required.'])
def test_deposit_duration_is_not_lease_duration(deposit):
    offer = interpret_offer('Rent $3,000 for a 12-month lease. ' + deposit)
    assert offer.lease_months == 12
    assert offer.clarification_reason is None


@pytest.mark.parametrize('text', [
    'The owner is agreeable to $3,000 or 3200.',
    'The owner is agreeable to $3,000–3200.',
    'Weekly rent is $750.',
    'Rent is $3,000 USD per month.',
    '$3,000 is not accepted.',
    'Rent $3,000 with move-in 2026-02-30.',
    'Rent $3,000 with move-in February 31.',
])
def test_unsupported_or_contradictory_terms_cannot_confirm_a_deal(text):
    offer = interpret_offer(text)
    assert offer.clarification_reason
    assert not offer.agreed


@pytest.mark.parametrize('move_in', ['2026-10-01', 'Sep 1', 'September 1, 2026', '1 Sep 2026'])
def test_calendar_move_in_dates(move_in):
    offer = interpret_offer(f'Rent $3,000 for a 12-month lease with move-in {move_in}.')
    assert offer.move_in == move_in
    assert offer.lease_months == 12
    assert offer.clarification_reason is None
