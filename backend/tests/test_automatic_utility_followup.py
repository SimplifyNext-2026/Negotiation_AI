from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient

from backend.app.adapters.messaging.base import MessagingSendError
from backend.app.adapters.messaging.simulator import SimulatedWhatsAppAdapter
from backend.app.domain.living_condition import LivingConditionField
from backend.app.main import app
from backend.app.orchestrator import ingest_demo_reply, ingest_inbound_reply
from backend.app.outreach.utility_followup import advance_utility_followups
from backend.app.persistence.database import SQLiteStore, store

client = TestClient(app)


@pytest.fixture(autouse=True)
def clean_state():
    store.reset()
    client.post('/api/imports/seed')
    yield
    store.reset()


def utility(persistence=store, listing_id='CSV_002'):
    return next(f for f in persistence.facts[listing_id] if f.field == LivingConditionField.UTILITY_FEE)


def test_automatic_question_reply_and_estimated_card_with_source_linkage():
    result = ingest_demo_reply('CSV_002', 'SOURCE', 'Utilities are separate.')
    assert not result['follow_up_required']
    assert utility().auto_follow_up_pending
    assert client.get('/api/listings/CSV_002').json()['utility'] == 'Estimate requested automatically'
    assert client.post('/api/listings/CSV_002/follow-ups', json={}).status_code == 422
    messages = store.messages['CSV_002']
    assert len(messages) == 2
    question = messages[-1]
    assert question.message_type == 'AUTO_UTILITY_FOLLOW_UP'
    assert question.reply_to_message_id == 'SOURCE'
    assert 'estimated monthly utility amount' in question.body
    assert question.contact_id == store.contacts['CSV_002'].contact_id
    advance_utility_followups()
    fact = utility()
    assert fact.value == 80
    assert fact.normalized_value == 'MONTHLY_ESTIMATE'
    assert not fact.needs_follow_up
    assert not fact.auto_follow_up_pending
    thread = client.get('/api/listings/CSV_002/conversation').json()
    assert len(thread) == 3
    assert thread[-1]['reply_to_message_id'] == question.message_id
    assert fact.source_message_id == thread[-1]['message_id']
    assert fact.fact_id in thread[-1]['source_fact_ids']
    assert client.get('/api/listings/CSV_002').json()['utility'] == '~S$80/month (estimate)'
    assert 'CSV_001' not in store.facts
    assert 'CSV_003' not in store.messages


def test_duplicate_replies_and_concurrent_ingestion_send_only_one_question():
    with ThreadPoolExecutor(max_workers=2) as pool:
        list(pool.map(lambda _: ingest_demo_reply('CSV_002', 'SOURCE', 'Utilities are separate.'), range(2)))
    assert len(store.utility_followups) == 1
    assert len(store.messages['CSV_002']) == 2
    advance_utility_followups()
    ingest_demo_reply('CSV_002', 'SOURCE', 'Utilities are separate.')
    advance_utility_followups()
    assert len(store.messages['CSV_002']) == 3
    assert utility().value == 80


def test_restart_resumes_pending_reply_without_duplicate_question():
    ingest_demo_reply('CSV_002', 'SOURCE', 'Utilities are separate.')
    reopened = SQLiteStore(store.database_path)
    assert utility(reopened).auto_follow_up_pending
    advance_utility_followups(reopened)
    assert utility(reopened).value == 80
    assert len(reopened.messages['CSV_002']) == 3
    advance_utility_followups(reopened)
    assert len(reopened.messages['CSV_002']) == 3


def test_still_ambiguous_reply_stops_for_review_instead_of_looping():
    ingest_demo_reply('CSV_002', 'SOURCE', 'Utilities are separate.')
    task = next(iter(store.utility_followups.values()))
    pending = store.pending_replies[task['conversation_id']]
    pending['body'] = "Sorry, I don't have an estimate."
    store.pending_replies[task['conversation_id']] = pending
    advance_utility_followups()
    advance_utility_followups()
    assert utility().needs_follow_up
    assert not utility().auto_follow_up_pending
    assert next(iter(store.utility_followups.values()))['status'] == 'NEEDS_REVIEW'
    assert len(store.messages['CSV_002']) == 3
    assert client.get('/api/listings/CSV_002').json()['status_label'] == 'Needs user review'


@pytest.mark.parametrize('answer', ['Utilities included.', 'Utilities are $80 per month.', 'Utilities are around $80 per month.'])
def test_clear_utility_answers_do_not_trigger_questions(answer):
    ingest_demo_reply('CSV_002', 'SOURCE', answer)
    assert not store.utility_followups
    assert len(store.messages['CSV_002']) == 1


def test_missing_consent_prevents_automatic_send():
    del store.consents[store.contacts['CSV_002'].contact_id]
    result = ingest_demo_reply('CSV_002', 'SOURCE', 'Utilities are separate.')
    assert result['follow_up_required']
    assert not store.utility_followups
    assert len(store.messages['CSV_002']) == 1


def test_send_failure_keeps_reply_and_unknown_fact_for_review(monkeypatch):
    def fail(*args, **kwargs):
        raise MessagingSendError('Local transport unavailable')
    monkeypatch.setattr(SimulatedWhatsAppAdapter, 'send_message', fail)
    result = ingest_demo_reply('CSV_002', 'SOURCE', 'Utilities are separate.')
    assert result['follow_up_required']
    assert not utility().auto_follow_up_pending
    assert len(store.messages['CSV_002']) == 1
    assert next(iter(store.utility_followups.values()))['status'] == 'FAILED'


def test_newer_explicit_answer_is_not_overwritten_by_queued_estimate():
    ingest_demo_reply('CSV_002', 'SOURCE', 'Utilities are separate.')
    ingest_demo_reply('CSV_002', 'NEWER', 'Utilities are $65 monthly.')
    advance_utility_followups()
    assert utility().value == 65
    assert utility().source_message_id == 'NEWER'


def test_unrelated_ambiguities_still_require_review():
    result = ingest_demo_reply('CSV_002', 'SOURCE', 'Utilities are separate. Visitors depend on approval.')
    assert result['follow_up_required']
    advance_utility_followups()
    assert not utility().needs_follow_up
    assert client.get('/api/listings/CSV_002').json()['status_label'] == 'Needs user review'


def test_negotiation_thread_includes_automatic_utility_conversation():
    from backend.app.negotiation.engine import NegotiationEngine
    from backend.app.negotiation.models import NegotiationTerms
    from backend.app.domain.negotiation import NegotiationAuthority
    engine = NegotiationEngine(SimulatedWhatsAppAdapter(response_delay_ms=0))
    session = engine.start('USER', 'CSV_002', NegotiationTerms(max_rent=1350, initial_rent=1200,
        authority=NegotiationAuthority(rent=True)))
    pending = store.pending_replies[session.conversation_id]
    pending['body'] = 'The owner is agreeable to $1,200/month, subject to contract. Utilities are separate.'
    store.pending_replies[session.conversation_id] = pending
    assert engine.advance(session.conversation_id)
    advance_utility_followups()
    messages = client.get(f'/api/negotiations/conversations/{session.conversation_id}/messages').json()
    assert len(messages) == 4
    assert messages[-2]['message_type'] == 'AUTO_UTILITY_FOLLOW_UP'
    assert messages[-1]['body'].startswith('Utilities are around $80')
    assert store.deals[session.conversation_id]['rent'] == 1200
    assert utility().value == 80


def test_failed_reply_processing_rolls_back_queue_and_resumes(monkeypatch):
    import backend.app.orchestrator as orchestrator
    ingest_demo_reply('CSV_002', 'SOURCE', 'Utilities are separate.')
    original = orchestrator.extract_facts
    def fail(*args, **kwargs):
        raise ValueError('Interrupted')
    monkeypatch.setattr(orchestrator, 'extract_facts', fail)
    with pytest.raises(ValueError):
        advance_utility_followups()
    assert len(store.messages['CSV_002']) == 2
    assert len(store.pending_replies) == 1
    monkeypatch.setattr(orchestrator, 'extract_facts', original)
    advance_utility_followups()
    assert utility().value == 80


@pytest.mark.parametrize('answer', ['Around $80 per month.', 'Usually about $80/month, depends on usage.'])
def test_short_answer_uses_question_context_and_preserves_original_message(answer):
    ingest_demo_reply('CSV_002', 'SOURCE', 'Utilities are separate.')
    task = next(iter(store.utility_followups.values()))
    pending = store.pending_replies[task['conversation_id']]
    pending['body'] = answer
    store.pending_replies[task['conversation_id']] = pending
    advance_utility_followups()
    assert utility().value == 80
    assert utility().normalized_value == 'MONTHLY_ESTIMATE'
    assert store.messages['CSV_002'][-1].body == answer


def test_reset_clears_automatic_question_state_and_queue():
    ingest_demo_reply('CSV_002', 'SOURCE', 'Utilities are separate.')
    assert store.utility_followups
    client.post('/api/simulator/reset')
    assert not store.utility_followups
    assert not store.pending_replies
