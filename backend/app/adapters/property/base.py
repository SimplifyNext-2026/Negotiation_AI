from abc import ABC, abstractmethod
from pathlib import Path

from backend.app.domain.listing import SearchListing
from backend.app.domain.policy import UserPolicy


class PropertySourceAdapter(ABC):
    @abstractmethod
    def import_listings(self, path: Path, permission_reference: str) -> dict:
        raise NotImplementedError


class SearchPropertySourceAdapter(ABC):
    """Source interface for the isolated deterministic search pipeline."""

    @abstractmethod
    def search(self, policy: UserPolicy) -> list[SearchListing]:
        raise NotImplementedError
