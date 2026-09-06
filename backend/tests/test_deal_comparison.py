"""Comparison decisions, cost provenance, completion, and session isolation."""
from fastapi.testclient import TestClient
import pytest

from backend.app.main import app
from backend.app.domain.living_condition import LivingConditionFact
from backend.app.negotiation.comparator import build_comparison
from backend.app.negotiation.models import NegotiationTerms
from backend.app.persistence.database import store
from backend.app.simulator.fixtures import seed_broker_listings


def session(listing_id, status='DEAL_FOUND', rent=1200, **updates):
    return dict(conversation_id='CONV_' + listing_id, session_id='COMPARE', listing_id=listing_id,
        listing_name='Room ' + listing_id, broker_name='Broker', contact_id='CONTACT_' + listing_id,
        status=status, terms=NegotiationTerms(max_rent=2000, initial_rent=1000,
            lease_months=12, move_in='2026-10-01').model_dump(),
        last_offer={'rent': rent, 'lease_months': 12, 'move_in': '2026-10-01'},
        **updates)


def fact(listing_id, value=80, normalized='MONTHLY_ESTIMATE', **updates):
    return LivingConditionFact(fact_id='UTIL_' + listing_id, listing_id=listing_id,
        field='UTILITY_FEE', value=value, normalized_value=normalized,
        source_type='BROKER_MESSAGE', source_message_id='MSG_UTIL_' + listing_id,
        confidence=.9, verified_at='2026-09-06T00:00:00Z', **updates)


def compare(sessions, *, facts=None, raw_rows=None, deals=None):
    if deals is None:
        deals = {s['conversation_id']: dict(s['last_offer']) for s in sessions if s['status'] == 'DEAL_FOUND'}
    return build_comparison(sessions, deals=deals, listings={}, facts=facts or {}, raw_rows=raw_rows or {})


def test_total_cost_can_reverse_rent_only_order_and_explains_it():
    result = compare([session('A', rent=1200), session('B', rent=1250)],
        facts={'A': [fact('A', 100)], 'B': [fact('B', 'included', 'FIXED_INCLUDED')]})
    first, second = result['rows']
    assert [first['listing_id'], second['listing_id']] == ['B', 'A']
    assert [first['monthly_total_max'], second['monthly_total_max']] == [1250, 1300]
    assert second['total_is_estimated']
    assert 'total monthly cost is higher' in second['ranking_reasons'][0]
    assert second['utilities']['source_message_id'] == 'MSG_UTIL_A'


def test_missing_utilities_are_not_free_and_latest_uncertainty_overrides_seed():
    result = compare([session('A', rent=1000), session('B', rent=1250)],
        facts={'A': [fact('A', 'separate', 'USAGE_BASED', needs_follow_up=True)],
               'B': [fact('B', 80)]}, raw_rows={'A': {'utility_fee': 'included'}})
    assert result['rows'][0]['listing_id'] == 'B'
    unknown = result['rows'][1]
    assert unknown['monthly_total_max'] is None
    assert 'total monthly cost is unknown' in unknown['ranking_reasons'][0]


def test_utility_range_and_pending_estimate():
    result = compare([session('A'), session('B')], facts={
        'A': [fact('A', [60, 100], 'MONTHLY_RANGE', needs_follow_up=True)],
        'B': [fact('B', auto_follow_up_pending=True)],
    })
    ranged, pending = result['rows']
    assert (ranged['monthly_total_min'], ranged['monthly_total_max']) == (1260, 1300)
    assert 'upper estimate' in ranged['ranking_reasons'][1]
    assert pending['utilities']['status'] == 'pending'
    assert pending['monthly_total_max'] is None


def test_five_outcomes_all_remain_visible_and_approval_is_not_finished():
    states = ['DEAL_FOUND', 'REJECTED', 'FAILED', 'MAX_NEGOTIATION_ROUNDS', 'USER_ESCALATION']
    sessions = [session(str(i), status) for i, status in enumerate(states)]
    result = compare(sessions)
    assert len(result['rows']) == 5
    assert not result['complete']
    assert result['completed_count'] == 4
    assert result['approval_count'] == 1
    sessions[-1]['status'] = 'REJECTED'
    final = compare(sessions)
    assert final['complete']
    assert final['completed_count'] == 5
    assert {row['listing_id'] for row in final['rows']} == {'0', '1', '2', '3', '4'}
    assert final['rows'][0]['status'] == 'DEAL_FOUND'


def test_term_fit_precedes_cost_and_approved_changes_remain_visible():
    compatible = session('A', rent=1500)
    changed = session('B', rent=1200)
    changed['last_offer']['lease_months'] = 24
    changed['last_offer']['move_in'] = '2026-11-01'
    result = compare([changed, compatible], raw_rows={'A': {'utility_fee': '0'}, 'B': {'utility_fee': '0'}})
    assert result['rows'][0]['listing_id'] == 'A'
    assert result['rows'][1]['lease_fit'] == 'mismatch'
    assert result['rows'][1]['move_in_fit'] == 'mismatch'
    assert 'compatibility concerns' in result['rows'][1]['ranking_reasons'][0]
    changed['original_terms'] = dict(changed['terms'])
    changed['terms'] = dict(changed['terms'], lease_months=24, move_in='2026-11-01')
    approved = compare([changed])['rows'][0]
    assert approved['lease_fit'] == 'approved'
    assert approved['move_in_fit'] == 'approved'
    assert approved['requested_lease_months'] == 12
    assert approved['requested_move_in'] == '2026-10-01'


def test_dates_are_compared_semantically_without_guessing_missing_years():
    item = session('A')
    item['last_offer']['move_in'] = 'October 1, 2026'
    assert compare([item])['rows'][0]['move_in_fit'] == 'matches'
    item['last_offer']['move_in'] = 'Oct 1'
    assert compare([item])['rows'][0]['move_in_fit'] == 'unknown'


def test_fewer_unresolved_conditions_break_equal_cost_ties():
    known = {'cooking_allowed': 'true', 'visitors_allowed': 'true', 'laundry_frequency': '2/week',
             'fridge_usage': 'shared', 'shared_bathroom_count': '2', 'utility_fee': '80'}
    result = compare([session('A'), session('B')], raw_rows={'A': {'utility_fee': '80'}, 'B': known})
    assert result['rows'][0]['listing_id'] == 'B'
    assert 'more unresolved conditions' in result['rows'][1]['ranking_reasons'][0]


def test_ambiguous_broker_quote_is_not_used_as_a_price():
    item = session('A', 'MAX_NEGOTIATION_ROUNDS')
    item['last_offer']['clarification_reason'] = 'Please clarify'
    row = compare([item])['rows'][0]
    assert row['rent'] is None
    assert row['rent_source'] == 'Asking rent only'
    assert 'Broker offer is ambiguous; terms were not confirmed' in row['unresolved_conditions']


def test_empty_comparison_is_not_complete():
    assert not compare([])['complete']


def test_api_scopes_comparison_to_user_and_shortlist_and_survives_reload():
    store.reset()
    seed_broker_listings()
    try:
        for listing_id in ('P01', 'P02', 'P03', 'P04'):
            item = session(listing_id)
            store.negotiations[item['conversation_id']] = item
            store.deals[item['conversation_id']] = dict(item['last_offer'], session_id='COMPARE',
                listing_id=listing_id, conversation_id=item['conversation_id'])
        other = session('OTHER')
        other['session_id'] = 'PRIVATE'
        store.negotiations[other['conversation_id']] = other
        client = TestClient(app)
        url = '/api/negotiations/sessions/COMPARE?listing_ids=P01&listing_ids=P02'
        response = client.get(url)
        assert response.status_code == 200
        payload = response.json()
        assert {row['listing_id'] for row in payload['comparison']['rows']} == {'P01', 'P02'}
        assert payload['comparison']['complete']
        assert client.get(url).json()['comparison'] == payload['comparison']
        partial = client.get(url + '&listing_ids=UNSTARTED').json()['comparison']
        assert not partial['complete']
        assert partial['total_count'] == 3
        assert all(s['listing_id'] != 'OTHER' for s in payload['conversations'])
    finally:
        store.reset()


def test_persisted_shortlist_does_not_change_when_search_changes():
    from backend.app.persistence.database import SQLiteStore
    store.reset()
    seed_broker_listings()
    try:
        client = TestClient(app)
        result = client.post('/api/negotiations/sessions', json={
            'session_id': 'COMPARE', 'listing_ids': ['P01', 'P02'],
            'terms': {'max_rent': 3500, 'initial_rent': 3200, 'authority': {'rent': True}},
        })
        assert result.status_code == 200
        assert store.negotiation_shortlists['COMPARE']['listing_ids'] == ['P01', 'P02']
        reopened = SQLiteStore(store.database_path)
        assert reopened.negotiation_shortlists['COMPARE']['listing_ids'] == ['P01', 'P02']
        assert client.post('/api/chat', json={'session_id': 'COMPARE', 'message': 'Jurong under $3500'}).status_code == 200
        payload = client.get('/api/negotiations/sessions/COMPARE').json()
        assert {r['listing_id'] for r in payload['comparison']['rows']} == {'P01', 'P02'}
        original = payload['conversations'][0]['original_terms']
        assert original['lease_months'] == 12
    finally:
        store.reset()
    assert not store.negotiation_shortlists


def test_unspecified_move_in_does_not_penalize_an_otherwise_cheaper_option():
    cheap, costly = session('A', rent=1200), session('B', rent=1400)
    for item in (cheap, costly):
        item['terms']['move_in'] = None
    cheap['last_offer']['move_in'] = None
    result = compare([cheap, costly], raw_rows={'A': {'utility_fee': '80'}, 'B': {'utility_fee': '80'}})
    assert result['rows'][0]['listing_id'] == 'A'
    assert result['rows'][0]['move_in_fit'] == 'unspecified'


def test_later_utility_answer_refreshes_a_completed_comparison():
    items = [session('A', rent=1200), session('B', rent=1250)]
    before = compare(items, facts={'B': [fact('B', 50)]})
    assert before['complete']
    assert before['rows'][0]['listing_id'] == 'B'
    after = compare(items, facts={'A': [fact('A', 20)], 'B': [fact('B', 50)]})
    assert after['complete']
    assert after['rows'][0]['listing_id'] == 'A'
    assert after['rows'][0]['monthly_total_max'] == 1220
