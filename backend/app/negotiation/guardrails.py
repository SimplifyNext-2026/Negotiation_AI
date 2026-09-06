from backend.app.negotiation.models import NegotiationTerms, ProposedAction


def validate_action(terms: NegotiationTerms, action: ProposedAction) -> str | None:
    if action.rent > terms.max_rent:
        return f"Rent ${action.rent:,} exceeds your ${terms.max_rent:,} budget."
    if not terms.authority.rent:
        return "The agent does not have permission to negotiate rent."
    if action.lease_months != terms.lease_months and not terms.authority.lease_term:
        return f"The broker requires a {action.lease_months}-month lease for ${action.rent:,}. The agent does not have permission to change lease duration."
    if action.move_in != terms.move_in and not terms.authority.move_in:
        return f"The broker requires move-in {action.move_in}. Approval is required to change the move-in date."
    return None
