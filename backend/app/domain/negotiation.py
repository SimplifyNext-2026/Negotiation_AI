from pydantic import BaseModel


class NegotiationAuthority(BaseModel):
    """Explicit permissions shared by requirement parsing and negotiation guardrails."""

    rent: bool = False
    move_in: bool = False
    lease_term: bool = False
    binding_acceptance: bool = False
