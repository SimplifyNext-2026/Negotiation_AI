from abc import ABC, abstractmethod
from pydantic import BaseModel
from backend.app.domain.conversation import ConversationMessage


class DeliveryResult(BaseModel):
    """Generic send receipt retained for outreach API compatibility."""
    message_id: str
    status: str
    channel: str
    body: str


class MessagingError(RuntimeError):
    pass


class MessagingConfigurationError(MessagingError):
    pass


class MessagingSendError(MessagingError):
    def __init__(self, message: str, *, code: str = "send_failed") -> None:
        super().__init__(message)
        self.code = code


class MessagingAdapter(ABC):
    channel: str

    @abstractmethod
    def send_message(self, conversation_id: str, contact_id: str, message: str) -> ConversationMessage:
        """Persist an outbound message and submit it to the channel."""
        raise NotImplementedError

    @abstractmethod
    def receive_message(self, conversation_id: str) -> ConversationMessage | None:
        """Persist and return the next available inbound message, without waiting."""
        raise NotImplementedError
