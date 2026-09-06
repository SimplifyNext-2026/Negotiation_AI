"""Claude as the strategy, behind the guardrails that already existed."""
import pytest

from backend.app.adapters.llm.base import LLMProvider, LLMProviderError
from backend.app.adapters.messaging.simulator import SimulatedWhatsAppAdapter
from backend.app.domain.negotiation import NegotiationAuthority, NegotiationMove
from backend.app.negotiation.agent import (
    STRATEGY_CLAUDE,
    STRATEGY_FALLBACK,
    STRATEGY_RULES,
    NegotiationAgent,
    brief,
    choose_action,
    propose_action,
)
from backend.app.negotiation.context import build_context
from backend.app.negotiation.engine import NegotiationEngine
from backend.app.negotiation.models import (
    NegotiationContext,
    NegotiationStatus,
    NegotiationTerms,
    Offer,
    SiblingNegotiation,
)
from backend.app.persistence.database import store
from backend.app.simulator.fixtures import seed_broker_listings


@pytest.fixture(autouse=True)
def clean_state():
    store.reset()
    seed_broker_listings()
    yield
    store.reset()


class StubProvider(LLMProvider):
    """Stands in for Claude so the suite stays offline and deterministic."""

    def __init__(self, move=None, error=None):
        self.move, self.error, self.briefings = move, error, []

    def parse_user_policy(self, text):
        raise NotImplementedError

    def propose_negotiation(self, briefing: str) -> NegotiationMove:
        self.briefings.append(briefing)
        if self.error is not None:
            raise self.error
        return self.move


def terms(**updates):
    return NegotiationTerms(max_rent=updates.pop('max_rent', 3500),
        initial_rent=updates.pop('initial_rent', 3200),
        move_in='Sep 1', authority=NegotiationAuthority(rent=True), **updates)


def engine(strategy=None):
    return NegotiationEngine(SimulatedWhatsAppAdapter(response_delay_ms=0), strategy=strategy)


def drain(runner, conversation_id):
    for _ in range(50):
        if not runner.advance(conversation_id):
            return store.negotiations[conversation_id]
    pytest.fail('Conversation did not terminate')


def test_the_model_chooses_the_counter_when_configured():
    provider = StubProvider(NegotiationMove(rent=3275, lease_months=12, rationale='Holding near my last offer.'))
    session = engine().start('USER', 'P01', terms())

    action, strategy = choose_action(session, Offer(rent=3450), NegotiationContext(),
                                     NegotiationAgent(provider))

    assert action.rent == 3275
    assert strategy == STRATEGY_CLAUDE
    assert action.rent != propose_action(session, Offer(rent=3450)).rent


def test_no_api_key_keeps_the_deterministic_counter():
    session = engine().start('USER', 'P01', terms())
    offer = Offer(rent=3450)

    action, strategy = choose_action(session, offer, NegotiationContext(), None)

    assert strategy == STRATEGY_RULES
    assert action == propose_action(session, offer, NegotiationContext())


def test_reset_during_counter_choice_does_not_restore_stale_state(monkeypatch):
    from backend.app.negotiation import engine as module
    runner = engine()
    session = runner.start('RESET', 'P01', terms())
    assert runner._receive(session.conversation_id)

    def reset_while_choosing(session, offer, context, strategy):
        action = propose_action(session, offer, context)
        store.reset()
        return action, STRATEGY_RULES

    monkeypatch.setattr(module, 'choose_action', reset_while_choosing)
    assert runner._counter(session.conversation_id) is False
    assert not store.negotiations
    assert not store.messages
    assert not store.pending_replies


def test_a_provider_failure_falls_back_instead_of_stalling():
    session = engine().start('USER', 'P01', terms())
    offer = Offer(rent=3450)
    agent = NegotiationAgent(StubProvider(error=LLMProviderError('Claude is unreachable')))

    action, strategy = choose_action(session, offer, NegotiationContext(), agent)

    assert strategy == STRATEGY_FALLBACK
    assert action == propose_action(session, offer, NegotiationContext())


def test_an_over_budget_proposal_escalates_instead_of_being_sent():
    """The guardrail was decorative while the strategy was arithmetic."""
    provider = StubProvider(NegotiationMove(rent=9999, lease_months=12, rationale='Ignoring the ceiling.'))
    runner = engine(NegotiationAgent(provider))
    session = runner.start('USER', 'P01', terms())
    pending = store.pending_replies[session.conversation_id]
    pending['body'] = 'The owner is asking $3,450/month.'
    store.pending_replies[session.conversation_id] = pending

    runner.advance(session.conversation_id)

    saved = store.negotiations[session.conversation_id]
    assert saved['status'] == NegotiationStatus.USER_ESCALATION
    assert saved['pending_action']['rent'] == 9999
    assert 'exceeds' in saved['reason']
    assert not any(m.body.find('9,999') > -1 for m in store.messages['P01'])


def test_the_guardrail_row_records_which_brain_proposed():
    provider = StubProvider(NegotiationMove(rent=3250, lease_months=12, rationale='Small concession.'))
    runner = engine(NegotiationAgent(provider))
    session = runner.start('USER', 'P01', terms())
    pending = store.pending_replies[session.conversation_id]
    pending['body'] = 'The owner is asking $3,450/month.'
    store.pending_replies[session.conversation_id] = pending

    runner.advance(session.conversation_id)

    # Rows are keyed by uuid, so identify them by their action rather than order.
    rows = {row['action']['rent']: row['strategy'] for row in store.guardrail_decisions.values()}
    assert rows[3200] == STRATEGY_RULES
    assert rows[3250] == STRATEGY_CLAUDE


def test_the_briefing_names_the_ceiling_authority_and_cheaper_alternative():
    session = engine().start('USER', 'P01', terms())
    context = NegotiationContext(siblings=[SiblingNegotiation(conversation_id='CONV_X',
        listing_id='P02', listing_name='Room X', status='WAITING_FOR_REPLY',
        asking_rent=3400, agreed_rent=3100)])

    text = brief(session, Offer(rent=3450), context)

    assert 'never exceed): $3,500' in text
    assert 'rent granted' in text and 'lease term not granted' in text
    assert 'already come back at $3,100' in text
    assert 'Room X' in text


def test_the_briefing_carries_the_thread_and_confirmed_facts():
    from backend.app.orchestrator import ingest_demo_reply
    session = engine().start('USER', 'P01', terms())
    ingest_demo_reply('P01', 'SRC', 'Cooking is allowed.')

    text = brief(session, Offer(rent=3450), build_context(session))

    assert 'COOKING_ALLOWED' in text
    assert 'This conversation so far:' in text
    assert 'you: Hi' in text


def test_a_model_backed_negotiation_still_terminates():
    provider = StubProvider(NegotiationMove(rent=3400, lease_months=12, rationale='Closing the gap.'))
    runner = engine(NegotiationAgent(provider))
    session = runner.start('USER', 'P01', terms())

    saved = drain(runner, session.conversation_id)

    assert saved['status'] in {NegotiationStatus.DEAL_FOUND, NegotiationStatus.REJECTED,
                               NegotiationStatus.MAX_NEGOTIATION_ROUNDS,
                               NegotiationStatus.USER_ESCALATION}
    assert provider.briefings


def test_no_store_transaction_is_open_while_the_model_thinks():
    """The reason advance() was split.

    transaction() holds a global lock, so a model call inside one would block
    every other request for its duration. Another thread must be able to read
    the store while the strategy is deciding.
    """
    from concurrent.futures import ThreadPoolExecutor

    observed = {}

    class Observing(StubProvider):
        def propose_negotiation(self, briefing):
            observed['open_transaction'] = store._transaction_connection is not None
            with ThreadPoolExecutor(max_workers=1) as pool:
                observed['other_thread_read'] = pool.submit(
                    lambda: store.listings['P01'].title
                ).result(timeout=5)
            return super().propose_negotiation(briefing)

    provider = Observing(NegotiationMove(rent=3250, lease_months=12, rationale='.'))
    runner = engine(NegotiationAgent(provider))
    session = runner.start('USER', 'P01', terms())
    pending = store.pending_replies[session.conversation_id]
    pending['body'] = 'The owner is asking $3,450/month.'
    store.pending_replies[session.conversation_id] = pending

    runner.advance(session.conversation_id)

    assert observed['open_transaction'] is False
    assert observed['other_thread_read'] == store.listings['P01'].title


def test_a_crash_between_reply_and_counter_is_resumed():
    """The counter now commits separately from the reply that prompted it."""
    provider = StubProvider(NegotiationMove(rent=3250, lease_months=12, rationale='.'))
    runner = engine(NegotiationAgent(provider))
    session = runner.start('USER', 'P01', terms())
    pending = store.pending_replies[session.conversation_id]
    pending['body'] = 'The owner is asking $3,450/month.'
    store.pending_replies[session.conversation_id] = pending

    # Take the reply in, then stop before countering, as a crash would.
    assert runner._receive(session.conversation_id)
    assert store.negotiations[session.conversation_id]['status'] == NegotiationStatus.ACTIVE
    outbound_before = len([m for m in store.messages['P01'] if m.direction.value == 'outbound'])

    # A fresh process picks the conversation back up on its next tick.
    resumed = engine(NegotiationAgent(StubProvider(
        NegotiationMove(rent=3250, lease_months=12, rationale='.'))))
    assert resumed.advance(session.conversation_id)

    saved = store.negotiations[session.conversation_id]
    assert saved['status'] == NegotiationStatus.WAITING_FOR_REPLY
    assert saved['last_action']['rent'] == 3250
    assert len([m for m in store.messages['P01'] if m.direction.value == 'outbound']) == outbound_before + 1


def test_the_worker_advances_conversations_concurrently():
    """Counters overlap instead of queueing behind each other.

    Each strategy call blocks; advancing the shortlist one at a time made that
    wait additive. The barrier below cannot be crossed unless the calls are in
    flight at the same time.
    """
    import threading

    from backend.app.negotiation import worker

    started = threading.Barrier(3, timeout=10)

    class Blocking(StubProvider):
        def propose_negotiation(self, briefing):
            started.wait()
            return super().propose_negotiation(briefing)

    provider = Blocking(NegotiationMove(rent=3250, lease_months=12, rationale='.'))
    runner = engine(NegotiationAgent(provider))
    for listing_id in ('P01', 'P02', 'P03'):
        session = runner.start('USER', listing_id, terms())
        pending = store.pending_replies[session.conversation_id]
        pending['body'] = 'The owner is asking $3,450/month.'
        store.pending_replies[session.conversation_id] = pending

    monkey = worker.NegotiationEngine
    worker.NegotiationEngine = lambda *a, **k: runner
    try:
        # Fails with a BrokenBarrierError if the counters run one after another.
        worker.tick()
    finally:
        worker.NegotiationEngine = monkey

    assert len(provider.briefings) == 3
    assert all(store.negotiations[c]['last_action']['rent'] == 3250
               for c in store.negotiations)


def firm_broker(runner, rent=1325, max_rent=1400):
    """A broker who names the same price no matter what is proposed."""
    session = runner.start('USER', 'P01', terms(max_rent=max_rent, initial_rent=1300))
    def hold(*args, **kwargs):
        return f'The owner is asking ${rent:,}/month and will not go lower.'
    runner.messaging.broker.reply = hold
    pending = store.pending_replies[session.conversation_id]
    pending['body'] = hold()
    store.pending_replies[session.conversation_id] = pending
    return session


def test_the_same_price_is_never_proposed_a_third_time():
    """A broker who refused twice has answered; a third ask spends a round to learn nothing."""
    stubborn = StubProvider(NegotiationMove(rent=1300, lease_months=12, rationale='Holding.'))
    runner = engine(NegotiationAgent(stubborn))
    session = firm_broker(runner)

    saved = drain(runner, session.conversation_id)

    sent = [m.body for m in store.messages['P01'] if m.direction.value == 'outbound']
    assert sum('$1,300' in body for body in sent) == 2
    assert saved['repeated_offers'] == 2
    assert saved['status'] == NegotiationStatus.DEAL_FOUND
    assert store.deals[session.conversation_id]['rent'] == 1325
    assert saved['rounds'] < saved['max_rounds']


def test_settling_still_passes_the_guardrail():
    """The broker's final price is a proposal like any other, not an exemption."""
    stubborn = StubProvider(NegotiationMove(rent=1300, lease_months=12, rationale='Holding.'))
    runner = engine(NegotiationAgent(stubborn))
    # Above the user's ceiling, so accepting it is not the agent's call.
    session = firm_broker(runner, rent=1395, max_rent=1350)

    saved = drain(runner, session.conversation_id)

    assert saved['status'] == NegotiationStatus.USER_ESCALATION
    assert saved['pending_action']['rent'] == 1395
    assert 'exceeds' in saved['reason']
    assert session.conversation_id not in store.deals


def test_a_moving_broker_resets_the_repeat_count():
    """Only an unchanged price counts; a conceding broker keeps the loop alive."""
    prices = iter([1340, 1330, 1320, 1310, 1300])
    class Conceding(StubProvider):
        def propose_negotiation(self, briefing):
            return NegotiationMove(rent=next(prices), lease_months=12, rationale='.')
    runner = engine(NegotiationAgent(Conceding()))
    session = firm_broker(runner)

    saved = drain(runner, session.conversation_id)

    assert saved['repeated_offers'] == 1
    assert saved['status'] == NegotiationStatus.MAX_NEGOTIATION_ROUNDS
