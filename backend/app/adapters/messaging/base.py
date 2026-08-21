from abc import ABC, abstractmethod


class MessagingAdapter(ABC):
    @abstractmethod
    def send_message(self, contact_phone: str, message: str) -> dict:
        raise NotImplementedError
