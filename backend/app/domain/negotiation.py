from pydantic import BaseModel


class NegotiationAuthority(BaseModel):
    """Parsed permissions only; this application does not execute negotiation."""

    rent: bool = False
    move_in: bool = False
    lease_term: bool = False
    binding_acceptance: bool = False
