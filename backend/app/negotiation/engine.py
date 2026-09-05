"""Durable negotiation loop. The only channel dependency is MessagingAdapter."""
from uuid import uuid4
from datetime import datetime, timezone
from backend.app.adapters.messaging.base import MessagingAdapter, MessagingError
from backend.app.events.event_bus import event_bus
from backend.app.negotiation.agent import propose_action
from backend.app.negotiation.context import build_context
from backend.app.negotiation.guardrails import validate_action
from backend.app.negotiation.models import NegotiationSession, NegotiationStatus as Status, NegotiationTerms, ProposedAction
from backend.app.negotiation.offer_interpreter import interpret_offer
from backend.app.negotiation.renderer import render_message
from backend.app.outreach.consent_service import can_contact
from backend.app.persistence.database import SQLiteStore, store


class NegotiationEngine:
    def __init__(self, messaging: MessagingAdapter, persistence: SQLiteStore = store):
        self.messaging = messaging
        self.store = persistence

    def save(self, session: NegotiationSession):
        self.store.negotiations[session.conversation_id] = session.model_dump(mode="json")
        event_bus.publish("NEGOTIATION_UPDATED", session.model_dump(mode="json"))

    def activity(self, session: NegotiationSession, text: str):
        payload = {"conversation_id": session.conversation_id, "session_id": session.session_id,
                   "listing_id": session.listing_id, "text": text, "timestamp": datetime.now(timezone.utc).isoformat()}
        self.store.agent_actions[uuid4().hex] = payload
        event_bus.publish("AGENT_ACTIVITY", payload)

    def start(self, session_id: str, listing_id: str, terms: NegotiationTerms, max_rounds: int = 5) -> NegotiationSession:
        with self.store.transaction():
            existing = next((s for s in self.store.negotiations.values()
                if s['session_id'] == session_id and s['listing_id'] == listing_id), None)
            if existing:
                return NegotiationSession.model_validate(existing)
            listing = self.store.listings[listing_id]
            contact = self.store.contacts[listing_id]
            session = NegotiationSession(conversation_id=f"CONV_{uuid4().hex}", session_id=session_id,
                listing_id=listing_id, contact_id=contact.contact_id, broker_name=contact.name,
                listing_name=listing.title, terms=terms, max_rounds=max_rounds,
                voice_variant=sum(s["session_id"] == session_id for s in self.store.negotiations.values()) % 5)
            self.send(session, propose_action(session, context=build_context(session, self.store)))
            return session

    def send(self, session: NegotiationSession, action: ProposedAction):
        if session.rounds >= session.max_rounds:
            session.status = Status.MAX_NEGOTIATION_ROUNDS
            session.reason = "Maximum negotiation rounds reached."
            self.save(session)
            return
        self.activity(session, "Checking policy...")
        reason = validate_action(session.terms, action)
        contact = self.store.contacts.get(session.listing_id)
        if contact is None or not contact.messaging_available or not can_contact(self.store.consents.get(session.contact_id), self.messaging.channel):
            reason = "Contact is not enabled for local outreach."
        self.store.guardrail_decisions[uuid4().hex] = {"conversation_id": session.conversation_id,
            "action": action.model_dump(), "passed": reason is None, "reason": reason}
        if reason:
            session.status = Status.USER_ESCALATION
            session.pending_action = action
            session.reason = reason
            self.activity(session, f"Approval required: {reason}")
            self.save(session)
            return
        self.activity(session, f"Guardrail passed. Sending ${action.rent:,} proposal...")
        try:
            message = self.messaging.send_message(session.conversation_id, session.contact_id,
                render_message(action, session.listing_name, initial=session.rounds == 0, round_number=session.rounds, voice=session.voice_variant))
        except MessagingError as exc:
            session.status = Status.FAILED
            session.reason = str(exc)
            self.save(session)
            return
        session.last_action = action
        session.pending_action = None
        session.reason = None
        session.rounds += 1
        session.status = Status.WAITING_FOR_REPLY
        event_bus.publish("MESSAGE_SENT", {"listing_id": session.listing_id, "message_id": message.message_id})
        self.activity(session, "Initial inquiry sent. Waiting for broker reply..." if session.rounds == 1 else "Message sent. Waiting for broker reply...")
        self.save(session)

    def advance(self, conversation_id: str) -> bool:
        with self.store.transaction():
            raw = self.store.negotiations.get(conversation_id)
            if raw is None:
                return False
            session = NegotiationSession.model_validate(raw)
            if session.status != Status.WAITING_FOR_REPLY:
                return False
            message = self.messaging.receive_message(conversation_id)
            if message is None:
                return False
            event_bus.publish("MESSAGE_RECEIVED", {"listing_id": session.listing_id, "message_id": message.message_id})
            self.activity(session, "Broker replied. Interpreting offer...")
            from backend.app.orchestrator import ingest_inbound_reply
            if any(word in message.body.casefold() for word in ("utilities", "utility", "electricity")):
                ingest_inbound_reply(session.listing_id, message.message_id, message.body,
                    received_at=message.created_at, channel=message.channel,
                    persisted_message=message, persistence=self.store)
            offer = interpret_offer(message.body)
            session.last_offer = offer
            self.store.offers[message.message_id] = {"conversation_id": conversation_id, **offer.model_dump()}
            self.activity(session, f"Interpreted rent: {offer.rent or 'not specified'}; lease: {offer.lease_months or 'unchanged'}; move-in: {offer.move_in or 'unchanged'}")
            if offer.rejected:
                session.status = Status.REJECTED
                session.reason = message.body
                self.save(session)
            elif offer.agreed and offer.rent is not None:
                candidate = ProposedAction(rent=offer.rent,
                    lease_months=offer.lease_months or session.last_action.lease_months,
                    move_in=offer.move_in or session.last_action.move_in)
                reason = validate_action(session.terms, candidate)
                self.store.guardrail_decisions[uuid4().hex] = {"conversation_id": conversation_id,
                    "action": candidate.model_dump(), "passed": reason is None, "reason": reason}
                if reason:
                    session.status = Status.USER_ESCALATION
                    session.pending_action = candidate
                    session.reason = reason
                else:
                    session.status = Status.DEAL_FOUND
                    listing = self.store.listings[session.listing_id]
                    self.store.deals[conversation_id] = {"conversation_id": conversation_id,
                        "session_id": session.session_id, "listing_id": session.listing_id,
                        "listing_name": session.listing_name, **candidate.model_dump(),
                        "mrt_minutes": listing.mrt_minutes, "binding": False}
                    self.activity(session, f"Deal found at ${offer.rent:,}/month; subject to final paperwork.")
                self.save(session)
            else:
                action = propose_action(session, offer, build_context(session, self.store))
                self.activity(session, f"Generating counter: ${action.rent:,}")
                self.send(session, action)
            return True

    def resolve(self, conversation_id: str, decision: str) -> NegotiationSession:
        with self.store.transaction():
            session = NegotiationSession.model_validate(self.store.negotiations[conversation_id])
            if session.status != Status.USER_ESCALATION or session.pending_action is None:
                raise ValueError("This conversation is not awaiting approval")
            action = session.pending_action.model_copy()
            self.activity(session, f"User decision: {decision}")
            if decision == "reject":
                session.status = Status.REJECTED
                session.reason = "User rejected the broker's condition."
                session.pending_action = None
                self.save(session)
            else:
                if decision == "allow_lease":
                    # Approve precisely this duration for this conversation only.
                    session.terms.lease_months = action.lease_months
                elif decision == "keep_lease":
                    action.lease_months = session.terms.lease_months
                    action.keep_lease = True
                elif decision == "allow_move_in":
                    session.terms.move_in = action.move_in
                else:
                    raise ValueError("Unknown approval decision")
                self.send(session, action)
            return session
