import socket
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.app.adapters.messaging.simulator import SimulatedWhatsAppAdapter
from backend.app.domain.negotiation import NegotiationAuthority
from backend.app.main import app
from backend.app.negotiation.engine import NegotiationEngine
from backend.app.negotiation.guardrails import validate_action
from backend.app.negotiation.models import NegotiationTerms, ProposedAction
from backend.app.persistence.database import SQLiteStore, store
from backend.app.simulator.broker import BrokerSimulator
from backend.app.simulator.fixtures import seed_broker_listings

SAMPLE = "Find me a furnished 2BR under $3,500. Prefer MRT within 10 minutes. Start negotiating from $3,200. Sep 1 is okay. Ask me before changing the lease duration."
client = TestClient(app)


@pytest.fixture(autouse=True)
def clean_state(monkeypatch):
    store.reset()
    seed_broker_listings()
    def no_network(*args, **kwargs):
        raise AssertionError('The simulator must never use a network connection')
    monkeypatch.setattr(socket, 'create_connection', no_network)
    yield
    store.reset()


def terms(**updates):
    return NegotiationTerms(max_rent=updates.pop('max_rent', 3500), initial_rent=3200,
        move_in='Sep 1', authority=NegotiationAuthority(rent=True), **updates)


def runner():
    return NegotiationEngine(SimulatedWhatsAppAdapter(response_delay_ms=0))


def drain(engine, conversation_id):
    for _ in range(50):
        if not engine.advance(conversation_id):
            return store.negotiations[conversation_id]
    pytest.fail('Conversation did not terminate')


def test_send_stores_generic_message_and_unique_identifiers():
    adapter = SimulatedWhatsAppAdapter(response_delay_ms=0)
    a = adapter.send_message('CONV_A', store.contacts['P01'].contact_id, 'Would $3,200/month work?')
    b = adapter.send_message('CONV_B', store.contacts['P01'].contact_id, 'Would $3,200/month work?')
    assert a.message_id != b.message_id
    assert a.conversation_id == 'CONV_A'
    assert a.listing_id == 'P01'
    assert a.contact_id == store.contacts['P01'].contact_id
    assert a.direction.value == 'outbound'
    assert a.created_at
    assert store.messages['P01'][0] == a
    reply = adapter.receive_message('CONV_A')
    assert reply.direction.value == 'inbound'
    assert '$3,350' in reply.body
    assert reply.reply_to_message_id == a.message_id
    assert adapter.receive_message('CONV_A') is None
    assert len(store.messages['P01']) == 3


@pytest.mark.parametrize('listing,message,rounds,expected', [
    ('P01', '$3,100/month', 1, 'too low'),
    ('P01', '$3,200/month', 1, '$3,350'),
    ('P01', '$3,300/month', 2, 'Yes'),
    ('P02', '$3,200/month', 1, '$3,250/month with move-in Sep 1'),
    ('P03', '$3,200/month for a 12-month lease', 1, '24-month lease'),
    ('P04', '$3,200/month', 2, 'offer is rejected'),
])
def test_broker_scenarios(listing, message, rounds, expected):
    assert expected.casefold() in BrokerSimulator().reply(listing, message, rounds).casefold()


def test_configurable_delay_without_sleep_and_restart():
    now = [100.0]
    adapter = SimulatedWhatsAppAdapter(response_delay_ms=1000, clock=lambda: now[0])
    adapter.send_message('DELAY', store.contacts['P01'].contact_id, '$3,200/month')
    assert adapter.receive_message('DELAY') is None
    now[0] += 0.999
    assert adapter.receive_message('DELAY') is None
    reopened = SQLiteStore(store.database_path)
    restored = SimulatedWhatsAppAdapter(reopened, clock=lambda: now[0])
    now[0] += .001
    assert restored.receive_message('DELAY') is not None
    assert restored.receive_message('DELAY') is None


def test_price_negotiation_has_real_multiple_rounds():
    engine = runner()
    session = engine.start('USER', 'P01', terms())
    result = drain(engine, session.conversation_id)
    assert result['status'] == 'DEAL_FOUND'
    assert result['rounds'] == 3
    assert store.deals[session.conversation_id]['rent'] == 3300
    outbound = [m.body for m in store.messages['P01'] if m.direction.value == 'outbound']
    assert ['$3,200' in outbound[0], '$3,275' in outbound[1], '$3,300' in outbound[2]] == [True]*3
    assert len(store.guardrail_decisions) == 4


def test_lease_escalation_stops_without_unauthorized_send():
    engine = runner()
    session = engine.start('USER', 'P03', terms())
    result = drain(engine, session.conversation_id)
    assert result['status'] == 'USER_ESCALATION'
    assert result['pending_action']['lease_months'] == 24
    assert result['rounds'] == 1
    assert len(store.messages['P03']) == 2
    assert not engine.advance(session.conversation_id)
    assert not store.pending_replies
    assert not store.deals


@pytest.mark.parametrize('decision,status,rent', [('allow_lease','DEAL_FOUND',3200),('reject','REJECTED',None),('keep_lease','DEAL_FOUND',3400)])
def test_approval_decisions_resume_only_after_explicit_choice(decision, status, rent):
    engine = runner()
    session = engine.start('USER', 'P03', terms())
    drain(engine, session.conversation_id)
    response = client.post(f'/api/negotiations/conversations/{session.conversation_id}/approval', json={'decision':decision})
    assert response.status_code == 200
    result = drain(engine, session.conversation_id)
    assert result['status'] == status
    if rent:
        assert store.deals[session.conversation_id]['rent'] == rent
        assert store.deals[session.conversation_id]['binding'] is False
    assert client.post(f'/api/negotiations/conversations/{session.conversation_id}/approval', json={'decision': decision}).status_code == 409


def test_rejection_scenario():
    engine = runner()
    session = engine.start('USER', 'P04', terms())
    assert drain(engine, session.conversation_id)['status'] == 'REJECTED'
    assert len(store.messages['P04']) == 4


def test_maximum_rounds_is_persisted_and_enforced():
    engine = runner()
    session = engine.start('USER', 'P01', terms(), max_rounds=2)
    result = drain(engine, session.conversation_id)
    assert result['status'] == 'MAX_NEGOTIATION_ROUNDS'
    assert result['rounds'] == 2
    assert len(store.messages['P01']) == 4
    assert not store.pending_replies
    assert not store.deals


def test_guardrails_budget_authority_and_consent():
    assert validate_action(terms(), ProposedAction(rent=3600, lease_months=12)) is not None
    unauthorized = terms()
    unauthorized.authority.rent = False
    result = runner().start('USER','P01',unauthorized)
    assert result.status.value == 'USER_ESCALATION'
    assert not store.messages
    assert not store.broker_states
    del store.consents[store.contacts['P02'].contact_id]
    blocked = runner().start('USER','P02',terms())
    assert blocked.status.value == 'USER_ESCALATION'
    assert not store.messages


def test_unapproved_move_in_requires_approval():
    policy = terms()
    policy.move_in = 'Oct 1'
    engine = runner()
    session = engine.start('USER','P02',policy)
    assert drain(engine, session.conversation_id)['status'] == 'USER_ESCALATION'
    engine.resolve(session.conversation_id, 'allow_move_in')
    assert drain(engine, session.conversation_id)['status'] == 'DEAL_FOUND'


def test_duplicate_start_and_concurrent_ticks_are_idempotent():
    engine = runner()
    with ThreadPoolExecutor(max_workers=2) as executor:
        sessions = list(executor.map(lambda _: engine.start('USER','P01',terms()), range(2)))
    assert sessions[0].conversation_id == sessions[1].conversation_id
    assert len(store.messages['P01']) == 1
    with ThreadPoolExecutor(max_workers=2) as executor:
        list(executor.map(lambda _: drain(engine, sessions[0].conversation_id), range(2)))
    assert len(store.messages['P01']) == 6
    assert len(store.deals) == 1


def test_restart_restores_negotiation_queue_and_audit():
    engine = runner()
    session = engine.start('USER','P01',terms())
    reopened = SQLiteStore(store.database_path)
    resumed = NegotiationEngine(SimulatedWhatsAppAdapter(reopened, response_delay_ms=0), reopened)
    assert drain(resumed, session.conversation_id)['status'] == 'DEAL_FOUND'
    assert len(reopened.offers) == 3
    assert len(reopened.guardrail_decisions) == 4
    assert len(reopened.agent_actions) > 0


def test_failed_processing_rolls_back_inbound_and_queue(monkeypatch):
    import backend.app.negotiation.engine as module
    engine = runner()
    session = engine.start('USER','P01',terms())
    original = module.interpret_offer
    def fail(text): raise ValueError('Interrupted processing')
    monkeypatch.setattr(module, 'interpret_offer', fail)
    with pytest.raises(ValueError): engine.advance(session.conversation_id)
    assert len(store.messages['P01']) == 1
    assert session.conversation_id in store.pending_replies
    monkeypatch.setattr(module, 'interpret_offer', original)
    assert drain(engine, session.conversation_id)['status'] == 'DEAL_FOUND'
    assert len(store.messages['P01']) == 6


def test_end_to_end_chat_shortlist_brokers_ranked_deals_and_reset():
    response = client.post('/api/chat', json={'session_id':'E2E','message':SAMPLE})
    assert response.status_code == 200, response.text
    assert [card['listing_id'] for card in response.json()['listings']] == ['P01','P02','P03']
    engine = runner()
    for conversation_id in list(store.negotiations): drain(engine, conversation_id)
    status = client.get('/api/negotiations/sessions/E2E').json()
    by_listing = {s['listing_id']:s for s in status['conversations']}
    assert {k:v['status'] for k,v in by_listing.items()} == {'P01':'DEAL_FOUND','P02':'DEAL_FOUND','P03':'USER_ESCALATION'}
    assert [d['rent'] for d in status['deals']] == [3250,3300]
    assert [d['rank'] for d in status['deals']] == [1,2]
    assert all(a['timestamp'] for a in status['activity'])
    for session in status['conversations']:
        messages = client.get(f"/api/negotiations/conversations/{session['conversation_id']}/messages").json()
        assert len(messages) >= 2
    assert client.post('/api/simulator/reset').status_code == 200
    assert len(store.listings) == 50
    for table in ['messages','offers','negotiations','deals','agent_actions','guardrail_decisions','broker_states','pending_replies']:
        assert not getattr(store, table)
    assert client.get('/api/simulator/status').json()['conversations'] == 0


def test_api_first_start_survives_frontend_seed_on_reload():
    store.reset()
    result = client.post('/api/negotiations/start', json={
        'session_id': 'API_FIRST', 'message': 'Clementi under S$3500, start negotiating'})
    assert result.status_code == 200
    shortlist = result.json()['listings']
    assert len(shortlist) == 5
    assert client.post('/api/imports/seed').status_code == 200
    assert len(store.listings) == 50
    assert all(card['listing_id'].startswith('CSV_') for card in shortlist)
    engine = runner()
    for conversation_id in list(store.negotiations):
        drain(engine, conversation_id)
    assert len(store.negotiations) == 5
    assert all(s['status'] != 'WAITING_FOR_REPLY' for s in store.negotiations.values())


def test_demo_negotiates_exact_chat_top_five_without_changing_search():
    for message in ['Find me a furnished under S$3500', 'clementi']:
        response = client.post('/api/chat', json={'session_id': 'FOLLOWUP', 'message': message})
        assert response.status_code == 200
    cards = response.json()['listings']
    ids = [card['listing_id'] for card in cards]
    policy = store.search_policies['FOLLOWUP'].model_dump()
    response = client.post('/api/negotiations/shortlist', json={'session_id': 'FOLLOWUP', 'listing_ids': ids})
    assert response.status_code == 200, response.text
    sessions = response.json()
    assert [s['listing_id'] for s in sessions] == ids
    assert len(sessions) == 5
    assert store.search_policies['FOLLOWUP'].model_dump() == policy
    engine = runner()
    for session, card in zip(sessions, cards):
        assert session['listing_name'] == card['title']
        assert session['broker_name'] == card['contact_name']
        assert session['terms']['initial_rent'] < card['monthly_rent']
        assert session['terms']['max_rent'] <= min(card['monthly_rent'], 3500)
        result = drain(engine, session['conversation_id'])
        assert result['status'] in {'DEAL_FOUND', 'USER_ESCALATION', 'REJECTED', 'MAX_NEGOTIATION_ROUNDS'}
        assert result['last_offer']['rent'] is not None or result['status'] == 'REJECTED'
    assert len({state['voice'] for state in store.broker_states.values()}) == 5
    duplicate = client.post('/api/negotiations/shortlist', json={'session_id': 'FOLLOWUP', 'listing_ids': ids})
    assert [s['conversation_id'] for s in duplicate.json()] == [s['conversation_id'] for s in sessions]
    assert len(store.negotiations) == 5


def test_shortlist_start_requires_current_search_and_rejects_stale_ids_atomically():
    response = client.post('/api/negotiations/shortlist', json={'session_id': 'MISSING', 'listing_ids': ['P01']})
    assert response.status_code == 422
    result = client.post('/api/chat', json={'session_id': 'STALE', 'message': 'Clementi under $3500'}).json()
    ids = [card['listing_id'] for card in result['listings']]
    for bad_ids in [ids[:-1], [*ids[:-1], 'P01'], [ids[0]] * 5]:
        response = client.post('/api/negotiations/shortlist', json={'session_id': 'STALE', 'listing_ids': bad_ids})
        assert response.status_code == 409
        assert not store.negotiations
    client.post('/api/chat', json={'session_id': 'STALE', 'message': 'Jurong East under $3500'})
    assert client.post('/api/negotiations/shortlist', json={'session_id': 'STALE', 'listing_ids': ids}).status_code == 409
    assert not store.negotiations


def test_shortlist_can_contain_fewer_than_five_and_keeps_lease_and_move_in():
    response = client.post('/api/chat', json={'session_id': 'FEWER',
        'message': 'Clementi under $1200'})
    ids = [card['listing_id'] for card in response.json()['listings']]
    assert 0 < len(ids) < 5
    policy = store.search_policies['FEWER']
    policy.lease_duration_months = 18
    policy.move_in_date = '2026-10-01'
    store.search_policies['FEWER'] = policy
    result = client.post('/api/negotiations/shortlist', json={'session_id': 'FEWER', 'listing_ids': ids})
    assert result.status_code == 200
    assert len(result.json()) == len(ids)
    assert all(s['terms']['lease_months'] == policy.lease_duration_months for s in result.json())
    assert all(s['terms']['move_in'] == policy.move_in_date for s in result.json())


def test_chat_followup_negotiates_the_existing_top_five():
    initial = client.post('/api/chat', json={'session_id': 'CHAT', 'message': 'Clementi under $3500'}).json()
    result = client.post('/api/chat', json={'session_id': 'CHAT', 'message': 'Negotiate these top 5 choices'}).json()
    assert [c['listing_id'] for c in result['listings']] == [c['listing_id'] for c in initial['listings']]
    assert len(store.negotiations) == 5


@pytest.mark.parametrize('voice', range(5))
def test_all_broker_voices_preserve_offer_semantics(voice):
    from backend.app.simulator.broker import load_scenarios, render_reply
    from backend.app.negotiation.offer_interpreter import interpret_offer
    scenario = load_scenarios()['P01'].model_copy(update={'voice': voice})
    for kind in ['counter', 'condition', 'agreed', 'rejected']:
        text = render_reply(scenario, kind, 3250, 1, 'for 24 mths with move-in 2026-10-01')
        offer = interpret_offer(text)
        assert offer.agreed == (kind == 'agreed')
        assert offer.rejected == (kind == 'rejected')
        if kind != 'rejected':
            assert offer.rent == 3250
            assert offer.lease_months == 24
            assert offer.move_in == '2026-10-01'


def test_listing_based_broker_survives_restart_and_never_uses_generic_fallback():
    from backend.app.simulator.broker import scenario_for_listing
    listing = store.listings['CSV_001']
    name = store.contacts[listing.listing_id].name
    profile = scenario_for_listing(listing, name)
    assert profile == scenario_for_listing(listing, name)
    engine = runner()
    policy = NegotiationTerms(max_rent=listing.monthly_rent, initial_rent=1000,
        authority=NegotiationAuthority(rent=True))
    session = engine.start('DYNAMIC', listing.listing_id, policy)
    reopened = SQLiteStore(store.database_path)
    resumed = NegotiationEngine(SimulatedWhatsAppAdapter(reopened, response_delay_ms=0), reopened)
    result = drain(resumed, session.conversation_id)
    assert result['last_offer']['rent'] is not None or result['status'] == 'REJECTED'
    assert not any('What monthly rent' in m.body for m in reopened.messages[listing.listing_id])


def test_regular_negotiation_chat_preserves_user_area_and_explains_no_matches():
    client.post('/api/chat', json={'session_id': 'AREA', 'message': 'clementi under $3500'})
    response = client.post('/api/chat', json={'session_id': 'AREA', 'message': SAMPLE})
    assert response.status_code == 200
    assert response.json()['listings'] == []
    assert response.json()['policy']['area']['names'][0] == 'Clementi'
    assert 'No broker conversations were started' in response.json()['reply']
    assert 'conversations are running' not in response.json()['reply']
    assert not store.negotiations


@pytest.mark.parametrize('body,rent', [
    ('The owner is agreeable to $3,000/month. Utilities are $80 per month.', 3000),
    ('The owner is agreeable to SGD 3,000 per month.', 3000),
])
def test_deals_use_monthly_rent_not_fees(body, rent):
    engine = runner()
    session = engine.start('PARSING', 'P01', terms())
    pending = store.pending_replies[session.conversation_id]
    store.pending_replies[session.conversation_id] = dict(pending, body=body)
    engine.advance(session.conversation_id)
    assert store.deals[session.conversation_id]['rent'] == rent


@pytest.mark.parametrize('body', [
    'The owner is not OK at $3,000.',
    'The owner is agreeable to $3,000 or $3,200 depending on the lease.',
    'Utilities are $80 per month.',
])
def test_uncertain_reply_requests_clarification_and_resumes_after_restart(body):
    engine = runner()
    session = engine.start('PARSING', 'P01', terms())
    pending = store.pending_replies[session.conversation_id]
    store.pending_replies[session.conversation_id] = dict(pending, body=body)
    # Persist the interpreted reply, then resume in a fresh engine/store.
    engine._receive(session.conversation_id)
    reopened = SQLiteStore(store.database_path)
    restored = NegotiationEngine(SimulatedWhatsAppAdapter(reopened, response_delay_ms=0), reopened)
    restored.advance(session.conversation_id)
    saved = reopened.negotiations[session.conversation_id]
    assert saved['status'] == 'WAITING_FOR_REPLY'
    assert saved['repeated_offers'] == 0
    assert session.conversation_id not in reopened.deals
    outgoing = [m for m in reopened.messages['P01'] if m.direction.value == 'outbound']
    assert outgoing[-1].body.startswith('Please clarify')
    assert '$' not in outgoing[-1].body
    # The clarification reply uses a distinct persisted message and resumes the loop.
    pending = reopened.pending_replies[session.conversation_id]
    reopened.pending_replies[session.conversation_id] = dict(pending,
        body='The owner is agreeable to SGD 3,000/month.')
    restored.advance(session.conversation_id)
    assert reopened.deals[session.conversation_id]['rent'] == 3000


def test_repeated_uncertainty_is_bounded_and_never_becomes_a_deal():
    engine = runner()
    session = engine.start('PARSING', 'P01', terms(), max_rounds=3)
    for _ in range(3):
        pending = store.pending_replies[session.conversation_id]
        store.pending_replies[session.conversation_id] = dict(pending, body='Maybe. Let me check.')
        engine.advance(session.conversation_id)
    assert store.negotiations[session.conversation_id]['status'] == 'MAX_NEGOTIATION_ROUNDS'
    assert session.conversation_id not in store.deals
    assert not engine.advance(session.conversation_id)


def test_uncertainty_does_not_consult_the_strategy():
    class UnexpectedStrategy:
        def propose(self, *args):
            pytest.fail('Uncertain terms must be clarified before consulting the strategy')

    engine = NegotiationEngine(SimulatedWhatsAppAdapter(response_delay_ms=0), strategy=UnexpectedStrategy())
    session = engine.start('PARSING', 'P01', terms())
    pending = store.pending_replies[session.conversation_id]
    store.pending_replies[session.conversation_id] = dict(pending, body='Rent $3,000 or $3,200.')
    engine.advance(session.conversation_id)
    assert store.negotiations[session.conversation_id]['status'] == 'WAITING_FOR_REPLY'


@pytest.mark.parametrize('listing_id', ['P01', 'P02', 'P03', 'P04'])
def test_simulator_answers_clarification_with_usable_terms(listing_id):
    from backend.app.negotiation.offer_interpreter import interpret_offer

    reply = BrokerSimulator().reply(listing_id, 'Please clarify the monthly rent and terms.', 2)
    offer = interpret_offer(reply)
    assert offer.rent is not None
    assert offer.clarification_reason is None
    assert not offer.agreed
