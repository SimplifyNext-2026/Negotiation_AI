from abc import ABC, abstractmethod

from pydantic import BaseModel


class DeliveryResult(BaseModel):
    message_id: str
    status: str
    channel: str
    body: str


class MessagingError(RuntimeError):
    """Base error for safe, user-facing messaging failures."""


class MessagingConfigurationError(MessagingError):
    """Raised when a messaging adapter cannot be configured safely."""


class MessagingSendError(MessagingError):
    """Raised when a configured provider rejects or cannot send a message."""

    def __init__(self, message: str, *, code: str = "send_failed") -> None:
        super().__init__(message)
        self.code = code


class MessagingAdapter(ABC):
    channel: str

    @abstractmethod
    def send_message(self, contact_phone: str, message: str) -> DeliveryResult:
        raise NotImplementedError
