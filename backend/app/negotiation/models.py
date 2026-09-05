from enum import Enum
from pydantic import BaseModel, Field, model_validator
from backend.app.domain.negotiation import NegotiationAuthority


class NegotiationStatus(str, Enum):
    ACTIVE = "ACTIVE"
    WAITING_FOR_REPLY = "WAITING_FOR_REPLY"
    DEAL_FOUND = "DEAL_FOUND"
    REJECTED = "REJECTED"
    USER_ESCALATION = "USER_ESCALATION"
    MAX_NEGOTIATION_ROUNDS = "MAX_NEGOTIATION_ROUNDS"
    FAILED = "FAILED"


class NegotiationTerms(BaseModel):
    max_rent: int = Field(gt=0)
    initial_rent: int = Field(gt=0)
    lease_months: int = Field(default=12, gt=0)
    move_in: str | None = None
    authority: NegotiationAuthority = Field(default_factory=NegotiationAuthority)

    @model_validator(mode="after")
    def within_budget(self):
        if self.initial_rent > self.max_rent:
            raise ValueError("Starting rent exceeds maximum budget")
        if self.authority.binding_acceptance:
            raise ValueError("Binding acceptance is not supported")
        return self


class ProposedAction(BaseModel):
    rent: int = Field(gt=0)
    lease_months: int = Field(gt=0)
    move_in: str | None = None
    keep_lease: bool = False


class Offer(BaseModel):
    rent: int | None = None
    lease_months: int | None = None
    move_in: str | None = None
    agreed: bool = False
    rejected: bool = False


class NegotiationSession(BaseModel):
    conversation_id: str
    session_id: str
    listing_id: str
    contact_id: str
    broker_name: str
    voice_variant: int = Field(default=0, ge=0, le=4)
    listing_name: str
    terms: NegotiationTerms
    status: NegotiationStatus = NegotiationStatus.ACTIVE
    rounds: int = 0
    max_rounds: int = Field(default=5, ge=1, le=50)
    last_action: ProposedAction | None = None
    pending_action: ProposedAction | None = None
    last_offer: Offer | None = None
    reason: str | None = None
