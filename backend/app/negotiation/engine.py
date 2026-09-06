"""Durable negotiation loop. The only channel dependency is MessagingAdapter."""
from uuid import uuid4
from datetime import datetime, timezone
from backend.app.adapters.messaging.base import MessagingAdapter, MessagingError
from backend.app.events.event_bus import event_bus
from backend.app.negotiation.agent import STRATEGY_RULES, STRATEGY_USER, choose_action, propose_action
from backend.app.negotiation.context import build_context
from backend.app.negotiation.guardrails import validate_action
from backend.app.negotiation.models import NegotiationSession, NegotiationStatus as Status, NegotiationTerms, ProposedAction
from backend.app.negotiation.offer_interpreter import interpret_offer
from backend.app.negotiation.renderer import render_message
from backend.app.outreach.consent_service import can_contact
from backend.app.persistence.database import SQLiteStore, store


class NegotiationEngine:
    def __init__(self, messaging: MessagingAdapter, persistence: SQLiteStore = store, strategy=None):
        self.messaging = messaging
        self.store = persistence
        # None means the deterministic counter; see agent.choose_action.
        self.strategy = strategy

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
                listing_name=listing.title, terms=terms, original_terms=terms.model_copy(deep=True), max_rounds=max_rounds,
                voice_variant=sum(s["session_id"] == session_id for s in self.store.negotiations.values()) % 5)
            self.send(session, propose_action(session, context=build_context(session, self.store)))
            return session

    def send(self, session: NegotiationSession, action: ProposedAction, strategy: str = STRATEGY_RULES,
             clarification: str | None = None):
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
            "action": action.model_dump(), "passed": reason is None, "reason": reason,
            "strategy": strategy}
        if reason:
            session.status = Status.USER_ESCALATION
            session.pending_action = action
            session.reason = reason
            self.activity(session, f"Approval required: {reason}")
            self.save(session)
            return
        self.activity(session, "Requesting clarification of broker terms..." if clarification else
                      f"Guardrail passed. Sending ${action.rent:,} proposal...")
        try:
            message = self.messaging.send_message(session.conversation_id, session.contact_id,
                clarification or render_message(action, session.listing_name, initial=session.rounds == 0, round_number=session.rounds, voice=session.voice_variant))
        except MessagingError as exc:
            session.status = Status.FAILED
            session.reason = str(exc)
            self.save(session)
            return
        session.repeated_offers = (
            session.repeated_offers + 1
            if session.last_action is not None and session.last_action.rent == action.rent
            else 1
        )
        if clarification:
            # A question is not another refusal of our previous monetary offer.
            session.repeated_offers = 0
        session.last_action = action
        session.pending_action = None
        session.reason = None
        session.rounds += 1
        session.status = Status.WAITING_FOR_REPLY
        event_bus.publish("MESSAGE_SENT", {"listing_id": session.listing_id, "message_id": message.message_id})
        self.activity(session, "Initial inquiry sent. Waiting for broker reply..." if session.rounds == 1 else "Message sent. Waiting for broker reply...")
        self.save(session)

    def advance(self, conversation_id: str) -> bool:
        if self._receive(conversation_id):
            self._counter(conversation_id)
            return True
        return self._counter(conversation_id)

    def _broker_terms(self, session: NegotiationSession, offer) -> ProposedAction:
        """The broker's standing position, expressed as an action we could take."""
        return ProposedAction(rent=offer.rent,
            lease_months=offer.lease_months or session.last_action.lease_months,
            move_in=offer.move_in or session.last_action.move_in)

    def _close_at(self, session: NegotiationSession, candidate: ProposedAction,
                  strategy: str, note: str) -> None:
        """Take a price as final, subject to the same guardrail as any proposal."""
        reason = validate_action(session.terms, candidate)
        self.store.guardrail_decisions[uuid4().hex] = {"conversation_id": session.conversation_id,
            "action": candidate.model_dump(), "passed": reason is None, "reason": reason,
            "strategy": strategy}
        if reason:
            session.status = Status.USER_ESCALATION
            session.pending_action = candidate
            session.reason = reason
            self.activity(session, f"Approval required: {reason}")
        else:
            session.status = Status.DEAL_FOUND
            listing = self.store.listings[session.listing_id]
            self.store.deals[session.conversation_id] = {"conversation_id": session.conversation_id,
                "session_id": session.session_id, "listing_id": session.listing_id,
                "listing_name": session.listing_name, **candidate.model_dump(),
                "mrt_minutes": listing.mrt_minutes, "binding": False}
            self.activity(session, note)
        self.save(session)

    def _broker_will_not_move(self, session: NegotiationSession, action: ProposedAction) -> bool:
        """True when this counter would ask a third time for a price twice refused.

        The broker has now answered the same question twice. Asking again spends
        a round to learn nothing, so their standing price is treated as final.
        """
        return (session.last_action is not None
                and action.rent == session.last_action.rent
                and session.repeated_offers >= 2
                and session.last_offer is not None
                and session.last_offer.rent is not None)

    def _receive(self, conversation_id: str) -> bool:
        """Take in one broker reply and record what it means. Sends nothing."""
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
                self._close_at(session, self._broker_terms(session, offer), STRATEGY_RULES,
                    f"Deal found at ${offer.rent:,}/month; subject to final paperwork.")
            else:
                # ACTIVE means "reply understood, counter still owed". _counter()
                # picks it up outside this transaction, and a crash in between
                # leaves the mark behind for the next tick to find.
                session.status = Status.ACTIVE
                self.save(session)
                return True
            return True

    def _counter(self, conversation_id: str) -> bool:
        """Decide, then send.

        The decision may call a language model, so it happens with no store
        transaction open. transaction() holds the global state lock for its
        whole body, and blocking it on a network call would stall every other
        request and the worker tick along with it.
        """
        with self.store.transaction():
            raw = self.store.negotiations.get(conversation_id)
            if raw is None:
                return False
            session = NegotiationSession.model_validate(raw)
            if session.status != Status.ACTIVE or session.last_offer is None:
                return False
            context = build_context(session, self.store)

        clarification = session.last_offer.clarification_reason
        if clarification:
            action, strategy = session.last_action, STRATEGY_RULES
        else:
            action, strategy = choose_action(session, session.last_offer, context, self.strategy)

        with self.store.transaction():
            raw = self.store.negotiations.get(conversation_id)
            if raw is None:
                # Reset removed this conversation while the strategy was deciding.
                return False
            current = NegotiationSession.model_validate(raw)
            if current.status != Status.ACTIVE or current.rounds != session.rounds:
                # Resolved or advanced while the decision was being made.
                return False
            if not clarification and self._broker_will_not_move(current, action):
                self.activity(current, f"Broker held at ${current.last_offer.rent:,} through two "
                    f"identical offers. Taking that as their final price.")
                self._close_at(current, self._broker_terms(current, current.last_offer), strategy,
                    f"Settled at ${current.last_offer.rent:,}/month; subject to final paperwork.")
                return True
            if not clarification:
                self.activity(current, f"Generating counter: ${action.rent:,}")
            self.send(current, action, strategy, clarification=clarification)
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
                self.send(session, action, STRATEGY_USER)
            return session
