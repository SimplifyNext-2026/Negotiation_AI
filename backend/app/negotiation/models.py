from enum import Enum
from pydantic import BaseModel, Field, model_validator
from backend.app.domain.conversation import ConversationMessage
from backend.app.domain.living_condition import LivingConditionFact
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
    clarification_reason: str | None = None


class SiblingNegotiation(BaseModel):
    """Another listing being negotiated for the same user search."""

    conversation_id: str
    listing_id: str
    listing_name: str
    status: NegotiationStatus
    rounds: int = 0
    asking_rent: int | None = None
    broker_rent: int | None = None
    agreed_rent: int | None = None

    @property
    def known_rent(self) -> int | None:
        """The firmest monthly price this conversation has produced, if any."""
        return self.agreed_rent if self.agreed_rent is not None else self.broker_rent


class NegotiationContext(BaseModel):
    """What the strategy may consider beyond the offer in front of it.

    Facts are every extracted living condition for the listing, ambiguous ones
    included; the consumer decides how much to trust each confidence score.
    """

    facts: list[LivingConditionFact] = Field(default_factory=list)
    history: list[ConversationMessage] = Field(default_factory=list)
    siblings: list[SiblingNegotiation] = Field(default_factory=list)

    @property
    def best_alternative(self) -> SiblingNegotiation | None:
        """The cheapest price secured elsewhere - the tenant's walk-away leverage."""
        priced = [sibling for sibling in self.siblings if sibling.known_rent is not None]
        if not priced:
            return None
        return min(priced, key=lambda sibling: (sibling.known_rent, sibling.conversation_id))


class NegotiationSession(BaseModel):
    conversation_id: str
    session_id: str
    listing_id: str
    contact_id: str
    broker_name: str
    voice_variant: int = Field(default=0, ge=0, le=4)
    listing_name: str
    terms: NegotiationTerms
    original_terms: NegotiationTerms | None = None
    status: NegotiationStatus = NegotiationStatus.ACTIVE
    rounds: int = 0
    max_rounds: int = Field(default=5, ge=1, le=50)
    last_action: ProposedAction | None = None
    pending_action: ProposedAction | None = None
    last_offer: Offer | None = None
    # How many times running the current last_action.rent has been sent. Asking
    # a third time tells the tenant nothing the second answer did not.
    repeated_offers: int = 0
    reason: str | None = None
