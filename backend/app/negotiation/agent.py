from backend.app.negotiation.models import (
    NegotiationContext,
    NegotiationSession,
    Offer,
    ProposedAction,
)


def propose_action(
    session: NegotiationSession,
    offer: Offer | None = None,
    context: NegotiationContext | None = None,
) -> ProposedAction:
    """Decide the next proposal.

    `context` carries the listing's facts, this broker thread, and the user's
    other negotiations. The arithmetic below deliberately ignores it: this step
    only proves the data reaches the strategy intact. A strategy that reads it
    goes behind the same validate_action guardrail that gates this one.
    """
    previous = session.last_action or ProposedAction(rent=session.terms.initial_rent,
        lease_months=session.terms.lease_months, move_in=session.terms.move_in)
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
