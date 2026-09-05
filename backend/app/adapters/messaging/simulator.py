from datetime import datetime, timezone
from time import time
from uuid import uuid4

from backend.app.adapters.messaging.base import MessagingAdapter, MessagingSendError
from backend.app.domain.conversation import ConversationMessage, ConversationSender, MessageDirection
from backend.app.persistence.database import SQLiteStore, store
from backend.app.simulator.broker import BrokerSimulator


class SimulatedWhatsAppAdapter(MessagingAdapter):
    channel = "SIMULATOR"

    def __init__(self, persistence: SQLiteStore = store, *, response_delay_ms: int | None = None,
                 broker: BrokerSimulator | None = None, clock=time):
        self.store = persistence
        self.delay = response_delay_ms
        self.broker = broker or BrokerSimulator()
        self.clock = clock

    def send_message(self, conversation_id: str, contact_id: str, message: str) -> ConversationMessage:
        with self.store.transaction():
            contact = next((c for c in self.store.contacts.values() if c.contact_id == contact_id), None)
            if contact is None or not message.strip():
                raise MessagingSendError("A known local contact and a nonempty message are required")
            if conversation_id in self.store.pending_replies:
                raise MessagingSendError("This conversation is already waiting for a reply")
            record = ConversationMessage(message_id=f"MSG_{uuid4().hex}", conversation_id=conversation_id,
                listing_id=contact.listing_id, contact_id=contact_id, sender=ConversationSender.AGENT,
                direction=MessageDirection.OUTBOUND, body=message, message_type="INITIAL_OUTREACH",
                created_at=datetime.now(timezone.utc).isoformat(), channel=self.channel)
            self._append(record)
            state = self.store.broker_states.get(conversation_id, {
                "rounds": 0, "voice": len(self.store.broker_states) % 5,
            })
            state["rounds"] += 1
            self.store.broker_states[conversation_id] = state
            listing = self.store.listings.get(contact.listing_id)
            scenario = self.broker.scenario(listing, contact.name) if listing else None
            if scenario and contact.listing_id not in self.broker.scenarios:
                # Spread voices across new conversations and persist the choice so
                # a broker keeps the same voice through counters and restarts.
                scenario = scenario.model_copy(update={"voice": state.get("voice", scenario.voice)})
            delay = self.delay if self.delay is not None else (scenario.response_delay_ms if scenario else 1000)
            self.store.pending_replies[conversation_id] = {
                "ready_at": self.clock() + max(0, delay) / 1000,
                "listing_id": contact.listing_id, "contact_id": contact_id,
                "reply_to_message_id": record.message_id,
                "message_id": f"MSG_{uuid4().hex}",
                "body": self.broker.reply(contact.listing_id, message, state["rounds"], scenario=scenario),
            }
            return record

    def receive_message(self, conversation_id: str) -> ConversationMessage | None:
        with self.store.transaction():
            pending = self.store.pending_replies.get(conversation_id)
            if pending is None or pending["ready_at"] > self.clock():
                return None
            record = ConversationMessage(**{k: v for k, v in pending.items() if k != "ready_at"},
                conversation_id=conversation_id, sender=ConversationSender.CONTACT,
                direction=MessageDirection.INBOUND, message_type="REPLY",
                created_at=datetime.now(timezone.utc).isoformat(), channel=self.channel)
            self._append(record)
            del self.store.pending_replies[conversation_id]
            return record

    def _append(self, message: ConversationMessage) -> None:
        records = self.store.messages.get(message.listing_id, [])
        if not any(item.message_id == message.message_id for item in records):
            self.store.messages[message.listing_id] = [*records, message]
