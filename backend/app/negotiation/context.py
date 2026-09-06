"""Assembles what the negotiation strategy is allowed to look at.

Kept out of agent.py so the strategy stays a pure function of its arguments.
That matters for what comes next: a model-backed strategy needs its inputs
handed to it explicitly, not fetched from a global store mid-decision.
"""
from backend.app.negotiation.models import (
    NegotiationContext,
    NegotiationSession,
    SiblingNegotiation,
)
from backend.app.persistence.database import SQLiteStore, store


def build_context(session: NegotiationSession, persistence: SQLiteStore = store) -> NegotiationContext:
    return NegotiationContext(
        facts=persistence.facts.get(session.listing_id, []),
        history=_history(session, persistence),
        siblings=_siblings(session, persistence),
    )


def _history(session: NegotiationSession, persistence: SQLiteStore) -> list:
    """This broker thread only.

    Linked utility clarifications live in their own conversation and are left
    out on purpose: whatever they established is already in the facts, and
    replaying them here would put the same answer in front of the strategy twice.
    """
    return [
        message
        for message in persistence.messages.get(session.listing_id, [])
        if message.conversation_id == session.conversation_id
    ]


def _siblings(session: NegotiationSession, persistence: SQLiteStore) -> list[SiblingNegotiation]:
    """The user's other negotiations, which is where cross-listing leverage lives."""
    siblings = []
    for raw in persistence.negotiations.values():
        if raw["session_id"] != session.session_id:
            continue
        if raw["conversation_id"] == session.conversation_id:
            continue
        listing = persistence.listings.get(raw["listing_id"])
        offer = raw.get("last_offer") or {}
        deal = persistence.deals.get(raw["conversation_id"]) or {}
        siblings.append(
            SiblingNegotiation(
                conversation_id=raw["conversation_id"],
                listing_id=raw["listing_id"],
                listing_name=raw["listing_name"],
                status=raw["status"],
                rounds=raw.get("rounds", 0),
                asking_rent=listing.monthly_rent if listing is not None else None,
                broker_rent=offer.get("rent"),
                agreed_rent=deal.get("rent"),
            )
        )
    return siblings
