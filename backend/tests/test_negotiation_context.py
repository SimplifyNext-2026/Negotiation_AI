"""The strategy's inputs. Step 1: prove the data arrives, change no decision."""
import pytest

from backend.app.adapters.messaging.simulator import SimulatedWhatsAppAdapter
from backend.app.domain.living_condition import LivingConditionField
from backend.app.domain.negotiation import NegotiationAuthority
from backend.app.negotiation.agent import propose_action
from backend.app.negotiation.context import build_context
from backend.app.negotiation.engine import NegotiationEngine
from backend.app.negotiation.models import (
    NegotiationContext,
    NegotiationSession,
    Offer,
    SiblingNegotiation,
)
from backend.app.orchestrator import ingest_demo_reply
from backend.app.persistence.database import store
from backend.app.simulator.fixtures import seed_broker_listings


@pytest.fixture(autouse=True)
def clean_state():
    store.reset()
    seed_broker_listings()
    yield
    store.reset()


def terms(**updates):
    from backend.app.negotiation.models import NegotiationTerms
    return NegotiationTerms(max_rent=updates.pop('max_rent', 3500), initial_rent=3200,
        move_in='Sep 1', authority=NegotiationAuthority(rent=True), **updates)


def engine():
    return NegotiationEngine(SimulatedWhatsAppAdapter(response_delay_ms=0))


def sibling(**updates):
    base = {'conversation_id': 'CONV_X', 'listing_id': 'P02', 'listing_name': 'Room X',
            'status': 'WAITING_FOR_REPLY'}
    return SiblingNegotiation(**{**base, **updates})


def test_context_carries_the_listing_facts_the_agent_never_saw():
    session = engine().start('USER', 'P01', terms())
    ingest_demo_reply('P01', 'SRC', 'Cooking is allowed. Utilities are $80 per month.')

    context = build_context(session)

    fields = {fact.field for fact in context.facts}
    assert LivingConditionField.COOKING_ALLOWED in fields
    assert LivingConditionField.UTILITY_FEE in fields


def test_history_is_this_broker_thread_only():
    session = engine().start('USER', 'P01', terms())
    # A demo reply lands on the same listing outside the negotiation conversation.
    ingest_demo_reply('P01', 'SRC', 'Cooking is allowed.')

    context = build_context(session)

    assert [message.conversation_id for message in context.history] == [session.conversation_id]
    assert 'SRC' not in [message.message_id for message in context.history]
    assert context.history[0].body.startswith('Hi')


def test_siblings_are_the_same_user_search_and_exclude_this_conversation():
    runner = engine()
    first = runner.start('USER', 'P01', terms())
    second = runner.start('USER', 'P02', terms())
    other_user = runner.start('SOMEONE_ELSE', 'P03', terms())

    context = build_context(first)

    assert [s.conversation_id for s in context.siblings] == [second.conversation_id]
    assert other_user.conversation_id not in [s.conversation_id for s in context.siblings]
    assert context.siblings[0].listing_name == store.listings['P02'].title
    assert context.siblings[0].asking_rent == store.listings['P02'].monthly_rent


def test_sibling_carries_the_price_the_other_broker_has_named():
    runner = engine()
    first = runner.start('USER', 'P01', terms())
    second = runner.start('USER', 'P02', terms())
    pending = store.pending_replies[second.conversation_id]
    pending['body'] = 'The owner is agreeable to $3,100/month, subject to contract.'
    store.pending_replies[second.conversation_id] = pending
    runner.advance(second.conversation_id)

    context = build_context(first)

    assert context.siblings[0].agreed_rent == 3100
    assert context.best_alternative.conversation_id == second.conversation_id


def test_best_alternative_is_the_cheapest_and_prefers_a_closed_deal():
    context = NegotiationContext(siblings=[
        sibling(conversation_id='CONV_A', broker_rent=3200),
        sibling(conversation_id='CONV_B', broker_rent=3400, agreed_rent=2900),
        sibling(conversation_id='CONV_C'),
    ])

    assert context.best_alternative.conversation_id == 'CONV_B'
    assert context.best_alternative.known_rent == 2900


def test_best_alternative_is_absent_until_a_broker_names_a_price():
    assert NegotiationContext().best_alternative is None
    assert NegotiationContext(siblings=[sibling()]).best_alternative is None


def test_supplying_context_does_not_change_any_proposal():
    """The regression guard for this step: plumbing only, no decision moved."""
    session = NegotiationSession(conversation_id='CONV_1', session_id='USER', listing_id='P01',
        contact_id='CONTACT_P01', broker_name='Broker', listing_name='Room', terms=terms())
    loaded = NegotiationContext(
        facts=store.facts.get('P01', []),
        siblings=[sibling(broker_rent=1)],
    )

    for offer in (None, Offer(), Offer(rent=3400), Offer(rent=3400, lease_months=24),
                  Offer(rent=3600), Offer(rent=3000)):
        assert propose_action(session, offer, loaded) == propose_action(session, offer)
