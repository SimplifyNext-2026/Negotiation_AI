import logging

from pydantic import ValidationError

from backend.app.adapters.llm.base import LLMProvider, LLMProviderError
from backend.app.domain.negotiation import NegotiationMove
from backend.app.negotiation.models import (
    NegotiationContext,
    NegotiationSession,
    Offer,
    ProposedAction,
)

logger = logging.getLogger(__name__)

STRATEGY_CLAUDE = "claude"
STRATEGY_RULES = "rules"
STRATEGY_FALLBACK = "fallback"
STRATEGY_USER = "user"


def propose_action(
    session: NegotiationSession,
    offer: Offer | None = None,
    context: NegotiationContext | None = None,
) -> ProposedAction:
    """The deterministic counter: concede half the gap, capped by the ceiling.

    This is the floor the demo falls back to with no API key, or when a
    provider call fails. It ignores `context` by design - reading leverage is
    a judgement call, and this path exists precisely to need no judgement.
    """
    previous = _previous_action(session)
    if offer is None or offer.rent is None:
        return previous.model_copy()
    rent = previous.rent
    if offer.rent > rent:
        # Concede half the gap, in $25 steps, while staying within the user's ceiling.
        rent = min(offer.rent, session.terms.max_rent, rent + max(25, ((offer.rent-rent)//50)*25))
    if offer.lease_months or offer.move_in:
        rent = min(offer.rent, session.terms.max_rent)
    return ProposedAction(rent=rent, lease_months=offer.lease_months or previous.lease_months,
        move_in=offer.move_in or previous.move_in, keep_lease=previous.keep_lease)


class NegotiationStrategyError(RuntimeError):
    """Raised when a provider cannot produce a usable counterproposal."""


class NegotiationAgent:
    """Claude as the strategy. Its output still passes validate_action."""

    def __init__(self, provider: LLMProvider):
        self._provider = provider

    def propose(
        self,
        session: NegotiationSession,
        offer: Offer,
        context: NegotiationContext,
    ) -> ProposedAction:
        previous = _previous_action(session)
        try:
            move = self._provider.propose_negotiation(brief(session, offer, context))
            move = NegotiationMove.model_validate(move)
        except (LLMProviderError, ValidationError, ValueError) as exc:
            raise NegotiationStrategyError(f"Could not choose a counter: {exc}") from exc
        return ProposedAction(
            rent=move.rent,
            lease_months=move.lease_months,
            move_in=move.move_in or previous.move_in,
            keep_lease=previous.keep_lease,
        )


def choose_action(
    session: NegotiationSession,
    offer: Offer,
    context: NegotiationContext,
    agent: NegotiationAgent | None = None,
) -> tuple[ProposedAction, str]:
    """Claude proposes; the arithmetic is the floor when it cannot.

    Nothing here is trusted. Whatever comes back goes through validate_action,
    which escalates to the user rather than sending an out-of-policy offer.
    """
    if agent is None:
        return propose_action(session, offer, context), STRATEGY_RULES
    try:
        return agent.propose(session, offer, context), STRATEGY_CLAUDE
    except NegotiationStrategyError:
        logger.warning("Negotiation strategy unavailable; using the deterministic counter")
        return propose_action(session, offer, context), STRATEGY_FALLBACK


def brief(session: NegotiationSession, offer: Offer, context: NegotiationContext) -> str:
    """Everything the strategy may consider, as one prompt-ready briefing."""
    previous = _previous_action(session)
    authority = session.terms.authority
    lines = [
        f"Listing: {session.listing_name}",
        f"Broker: {session.broker_name}",
        f"Rent ceiling (never exceed): ${session.terms.max_rent:,}",
        f"Your previous offer: ${previous.rent:,} for a {previous.lease_months}-month lease"
        + (f", move-in {previous.move_in}" if previous.move_in else ""),
        f"Round {session.rounds} of {session.max_rounds}",
        "Authority: rent "
        + _granted(authority.rent)
        + ", lease term "
        + _granted(authority.lease_term)
        + ", move-in "
        + _granted(authority.move_in),
        "",
        "The broker's latest position:",
        f"  rent {_money(offer.rent)}, lease {offer.lease_months or 'unchanged'}, "
        f"move-in {offer.move_in or 'unchanged'}",
    ]
    if context.facts:
        lines += ["", "Confirmed about this room:"]
        lines += [
            f"  {fact.field.value}: {fact.value}"
            for fact in context.facts
            if not fact.needs_follow_up
        ]
    alternative = context.best_alternative
    if alternative is not None:
        lines += [
            "",
            "Your leverage: another listing in this search has already come back at "
            f"${alternative.known_rent:,} ({alternative.listing_name}, asking "
            f"{_money(alternative.asking_rent)}).",
        ]
    if context.history:
        lines += ["", "This conversation so far:"]
        lines += [
            f"  {'you' if message.direction.value == 'outbound' else 'broker'}: {message.body}"
            for message in context.history[-6:]
        ]
    return "\n".join(lines)


def _previous_action(session: NegotiationSession) -> ProposedAction:
    return session.last_action or ProposedAction(
        rent=session.terms.initial_rent,
        lease_months=session.terms.lease_months,
        move_in=session.terms.move_in,
    )


def _granted(allowed: bool) -> str:
    return "granted" if allowed else "not granted"


def _money(amount: int | None) -> str:
    return f"${amount:,}" if amount is not None else "not stated"
