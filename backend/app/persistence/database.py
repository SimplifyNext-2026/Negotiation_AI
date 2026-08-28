from backend.app.domain.consent import ConsentRecord
from backend.app.domain.contact import Contact
from backend.app.domain.conversation import ConversationMessage
from backend.app.domain.imports import CompanyListingImport
from backend.app.domain.listing import Listing
from backend.app.domain.living_condition import LivingConditionFact
from backend.app.domain.outreach import OutreachSession
from backend.app.domain.search_policy import UserSearchPolicy


class InMemoryStore:
    def __init__(self) -> None:
        self.import_record: CompanyListingImport | None = None
        self.listings: dict[str, Listing] = {}
        self.contacts: dict[str, Contact] = {}
        self.consents: dict[str, ConsentRecord] = {}
        self.facts: dict[str, list[LivingConditionFact]] = {}
        self.outreach: dict[str, OutreachSession] = {}
        self.messages: dict[str, list[ConversationMessage]] = {}
        self.raw_rows: dict[str, dict[str, str]] = {}
        self.validation_errors: list[str] = []
        self.search_policies: dict[str, UserSearchPolicy] = {}

    def reset(self) -> None:
        self.__init__()


store = InMemoryStore()
