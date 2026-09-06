"""One automatic utility clarification per enquiry, persisted across restarts."""
from uuid import uuid4

from backend.app.adapters.messaging.base import MessagingError
from backend.app.adapters.messaging.factory import build_messaging_adapter
from backend.app.agents.followup_agent import build_follow_up
from backend.app.config import settings
from backend.app.domain.living_condition import LivingConditionField
from backend.app.events.event_bus import event_bus
from backend.app.outreach.consent_service import can_contact
from backend.app.persistence.database import SQLiteStore, store


def request_utility_estimate(listing_id: str, source_message_id: str, conversation_id: str | None = None, *, persistence: SQLiteStore = store) -> None:
    """Called inside inbound ingestion's transaction; never contact unrelated listings."""
    store = persistence
    facts = store.facts.get(listing_id, [])
    utility = next((f for f in facts if f.field == LivingConditionField.UTILITY_FEE), None)
    if utility is None or not utility.needs_follow_up:
        return
    key = f"UTILITY_{conversation_id or listing_id}"
    if key in store.utility_followups:
        return
    # Do not ask a second question while another enquiry for this listing awaits one.
    if any(task['listing_id'] == listing_id and task['status'] == 'WAITING_FOR_REPLY'
           for task in store.utility_followups.values()):
        utility.auto_follow_up_pending = True
        store.facts[listing_id] = facts
        return
    adapter = build_messaging_adapter(settings, store)
    contact = store.contacts.get(listing_id)
    if not contact or not contact.messaging_available or not can_contact(store.consents.get(contact.contact_id), adapter.channel):
        return
    task = {'listing_id': listing_id, 'source_message_id': source_message_id,
            'parent_conversation_id': conversation_id, 'conversation_id': f"UTIL_{uuid4().hex}",
            'status': 'WAITING_FOR_REPLY'}
    try:
        message = adapter.send_message(task['conversation_id'], contact.contact_id, build_follow_up(utility))
    except MessagingError as exc:
        store.utility_followups[key] = {**task, 'status': 'FAILED', 'reason': str(exc)}
        return
    message.message_type = 'AUTO_UTILITY_FOLLOW_UP'
    message.reply_to_message_id = source_message_id
    store.messages[listing_id] = [message if m.message_id == message.message_id else m
                                  for m in store.messages[listing_id]]
    store.utility_followups[key] = {**task, 'question_message_id': message.message_id}
    utility.auto_follow_up_pending = True
    store.facts[listing_id] = facts
    outreach = store.outreach.get(listing_id)
    if outreach:
        outreach.last_message_at = message.created_at
        store.outreach[listing_id] = outreach
    event_bus.publish('MESSAGE_SENT', {'listing_id': listing_id, 'message_id': message.message_id,
        'status': 'Utility estimate requested automatically'})


def advance_utility_followups(persistence: SQLiteStore = store) -> None:
    store = persistence
    from backend.app.orchestrator import ingest_inbound_reply
    adapter = build_messaging_adapter(settings, store)
    with store.transaction():
        for key, task in list(store.utility_followups.items()):
            if task['status'] != 'WAITING_FOR_REPLY':
                continue
            message = adapter.receive_message(task['conversation_id'])
            if message is None:
                continue
            listing_id = task['listing_id']
            # A newer answer may have resolved utilities while this reply was queued.
            current = next((f for f in store.facts.get(listing_id, [])
                            if f.field == LivingConditionField.UTILITY_FEE), None)
            if current is not None and not current.needs_follow_up:
                task['status'] = 'RESOLVED'
            else:
                ingest_inbound_reply(listing_id, message.message_id, message.body,
                    received_at=message.created_at, channel=message.channel,
                    reply_to_message_id=message.reply_to_message_id,
                    persisted_message=message, auto_follow_up=False, utility_reply=True, persistence=store)
                facts = store.facts.get(listing_id, [])
                utility = next((f for f in facts if f.field == LivingConditionField.UTILITY_FEE), None)
                if utility:
                    utility.auto_follow_up_pending = False
                    store.facts[listing_id] = facts
                task['status'] = 'RESOLVED' if utility and not utility.needs_follow_up else 'NEEDS_REVIEW'
                from backend.app.orchestrator import _sync_listing_reply_state
                _sync_listing_reply_state(listing_id, persistence=store)
            store.utility_followups[key] = task
            event_bus.publish('FACT_EXTRACTED', {'listing_id': listing_id, 'message_id': message.message_id,
                'field': 'UTILITY_FEE', 'status': task['status']})
