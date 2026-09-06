from pydantic import BaseModel, Field


class NegotiationAuthority(BaseModel):
    """Explicit permissions shared by requirement parsing and negotiation guardrails."""

    rent: bool = False
    move_in: bool = False
    lease_term: bool = False
    binding_acceptance: bool = False


class NegotiationMove(BaseModel):
    """One counterproposal, as a model is allowed to express it.

    Deliberately narrower than ProposedAction: keep_lease records a user
    approval and is never the model's to set. The rationale is the model's
    own reasoning, kept so a decision can be audited after the fact.
    """

    rent: int = Field(gt=0, description="Monthly rent in whole Singapore dollars")
    lease_months: int = Field(gt=0, description="Lease length in months")
    move_in: str | None = Field(default=None, description="Move-in date, or null to keep the current one")
    rationale: str = Field(default="", description="One sentence on why this is the right move")
